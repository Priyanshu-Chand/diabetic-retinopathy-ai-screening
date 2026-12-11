"""Ownership-checked report generation and idempotent persistence."""

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from backend.app.core.config import settings
from backend.app.models.document_embedding import DocumentEmbedding
from backend.app.models.knowledge_document import KnowledgeDocument
from backend.app.models.patient import Patient
from backend.app.models.prediction import Prediction
from backend.app.models.report import Report, ReportVersion
from backend.app.models.retinal_image import RetinalImage
from backend.app.services.dr_interpretation_service import interpret_prediction
from backend.app.services.gemini_report_service import GeminiReportError, gemini_report_service
from backend.app.services.knowledge_embeddings import embedding_model_version
from backend.app.services.knowledge_retrieval import retrieve_knowledge
from backend.app.services.report_content import (
    ReportValidationError,
    assemble_report,
    validate_education_response,
    validate_model_scores,
)


class ReportGenerationError(RuntimeError):
    pass


class ReportValidationFailure(ReportGenerationError):
    pass


def _latest_report_version(db: Session, report_id: uuid.UUID) -> ReportVersion | None:
    return db.scalar(
        select(ReportVersion)
        .where(ReportVersion.report_id == report_id)
        .order_by(ReportVersion.version_number.desc())
        .limit(1)
    )


def generate_or_get_patient_report(
    db: Session, *, user_id: uuid.UUID, prediction_id: uuid.UUID
) -> tuple[Report, ReportVersion]:
    patient = db.scalar(select(Patient).where(Patient.user_id == user_id))
    if patient is None:
        raise LookupError("Patient profile not found.")

    prediction_row = db.execute(
        select(Prediction, RetinalImage)
        .join(RetinalImage, RetinalImage.id == Prediction.retinal_image_id)
        .where(Prediction.id == prediction_id, RetinalImage.patient_id == patient.id)
    ).first()
    if prediction_row is None:
        raise LookupError("Prediction not found.")
    prediction, image = prediction_row
    if prediction.status != "COMPLETED":
        raise ValueError("A report can only be generated from a completed prediction.")
    if prediction.predicted_grade not in range(5):
        raise ValueError("A report requires a stored predicted grade from 0 through 4.")
    validate_model_scores(prediction.class_probabilities)

    # Serialize report-generation requests for this prediction. The database's existing
    # unique constraint remains the final guard against duplicate report rows.
    lock_key = int.from_bytes(prediction_id.bytes[:8], "big", signed=True)
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
    report = db.scalar(
        select(Report)
        .where(Report.prediction_id == prediction.id, Report.patient_id == patient.id)
        .options(selectinload(Report.versions))
    )
    if report is not None:
        version = _latest_report_version(db, report.id)
        if version is None:
            raise ReportGenerationError("The existing report has no saved version and was left unchanged.")
        return report, version

    interpretation = interpret_prediction(
        prediction_id=prediction.id,
        retinal_image_id=prediction.retinal_image_id,
        requested_by_user_id=prediction.requested_by_user_id,
        predicted_grade=prediction.predicted_grade,
        class_scores=prediction.class_probabilities,
        model_name=prediction.model_name,
        model_version=prediction.model_version,
        uncertainty_score=prediction.uncertainty_score,
        prediction_status=prediction.status,
    )

    retrieved_sources: list[dict[str, Any]] = []
    available_count = db.scalar(
        select(func.count(DocumentEmbedding.id))
        .join(KnowledgeDocument, KnowledgeDocument.id == DocumentEmbedding.knowledge_document_id)
        .where(
            KnowledgeDocument.verification_status == "APPROVED",
            KnowledgeDocument.is_active.is_(True),
            KnowledgeDocument.status == "PROCESSED",
            DocumentEmbedding.ingestion_version == KnowledgeDocument.current_ingestion_version,
            DocumentEmbedding.embedding_model == embedding_model_version(),
        )
    ) or 0
    if available_count:
        query = (
            f"Diabetic retinopathy Grade {prediction.predicted_grade}, "
            f"{interpretation['severity_label']}; general educational information and eye-care guidance."
        )
        try:
            retrieval = retrieve_knowledge(
                db, query, top_k=settings.REPORT_MAX_RETRIEVED_SOURCES
            )
            retrieved_sources = retrieval["results"] if retrieval["status"] == "FOUND" else []
        except Exception as error:
            raise ReportGenerationError("Approved medical references could not be retrieved.") from error

    try:
        raw_education = gemini_report_service.generate_education(
            prediction={
                "predicted_grade": prediction.predicted_grade,
                "class_probabilities": prediction.class_probabilities,
                "review_status": prediction.review_status,
                "model_name": prediction.model_name,
                "model_version": prediction.model_version,
            },
            interpretation=interpretation,
            retrieved_sources=retrieved_sources,
        )
        education = validate_education_response(raw_education, retrieved_sources)
        structured, cited_sources = assemble_report(
            report_id=str(uuid.uuid4()),
            created_at=datetime.now(timezone.utc).isoformat(),
            patient_reference=patient.patient_code,
            patient_details={
                "full_name": getattr(getattr(patient, "user", None), "full_name", None),
                "patient_reference": patient.patient_code,
                "date_of_birth": (
                    patient.date_of_birth.isoformat()
                    if getattr(patient, "date_of_birth", None) else None
                ),
                "gender": getattr(patient, "gender", None),
            },
            prediction={
                "id": prediction.id,
                "retinal_image_id": prediction.retinal_image_id,
                "eye_side": image.eye_side,
                "model_name": prediction.model_name,
                "model_version": prediction.model_version,
                "predicted_grade": prediction.predicted_grade,
                "class_probabilities": prediction.class_probabilities,
            },
            interpretation=interpretation,
            educational_information=education,
            retrieved_sources=retrieved_sources,
        )
    except ReportValidationError as error:
        raise ReportValidationFailure("Gemini returned content that failed report safety validation.") from error
    except GeminiReportError as error:
        raise ReportGenerationError("A safe, source-validated report could not be generated.") from error

    report_id = uuid.UUID(structured["report_id"])
    created_at = datetime.fromisoformat(structured["report_created_at"])
    report = Report(
        id=report_id,
        prediction_id=prediction.id,
        patient_id=patient.id,
        created_by_user_id=user_id,
        title="RetinaCare AI Screening Report",
        status="DRAFT",
        created_at=created_at,
        updated_at=created_at,
    )
    version = ReportVersion(
        id=uuid.uuid4(),
        report_id=report_id,
        created_by_user_id=user_id,
        version_number=1,
        version_type="AI_GENERATED",
        content=json.dumps(structured, ensure_ascii=False, separators=(",", ":")),
        structured_findings=structured,
        cited_sources=cited_sources,
        created_at=created_at,
    )
    db.add(report)
    db.add(version)
    try:
        db.commit()
        db.refresh(report)
        db.refresh(version)
    except Exception:
        db.rollback()
        raise
    return report, version
