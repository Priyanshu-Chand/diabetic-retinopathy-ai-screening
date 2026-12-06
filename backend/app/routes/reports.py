"""Patient-owned, immutable-version AI screening reports."""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.core.dependencies import get_current_user
from backend.app.database.session import get_db
from backend.app.models.patient import Patient
from backend.app.models.report import Report, ReportVersion
from backend.app.models.user import User
from backend.app.schemas.report import ReportResponse
from backend.app.services.report_generation_service import (
    ReportGenerationError, ReportValidationFailure, generate_or_get_patient_report,
)
from backend.app.services.report_pdf_service import create_report_pdf, resolve_report_pdf


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reports", tags=["Screening Reports"])


def _require_patient(user: User) -> None:
    if user.role != "PATIENT":
        raise HTTPException(status_code=403, detail="Patient access is required.")


def _get_patient(db: Session, user: User) -> Patient:
    patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient profile not found.")
    return patient


def _serialize_report(report: Report) -> dict:
    versions = sorted(report.versions, key=lambda item: item.version_number)
    return {
        "id": report.id,
        "patient_id": report.patient_id,
        "prediction_id": report.prediction_id,
        "title": report.title,
        "status": report.status,
        "created_at": report.created_at,
        "versions": [
            {
                "id": version.id,
                "version_number": version.version_number,
                "version_type": version.version_type,
                "structured_findings": version.structured_findings,
                "cited_sources": version.cited_sources,
                "created_at": version.created_at,
                "pdf_available": bool(version.pdf_storage_path),
            }
            for version in versions
        ],
    }


def _owned_report(db: Session, patient_id: UUID, report_id: UUID) -> Report:
    report = db.scalar(
        select(Report)
        .where(Report.id == report_id, Report.patient_id == patient_id)
        .options(selectinload(Report.versions))
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return report


def _ensure_generated_pdf(db: Session, report: Report, version: ReportVersion) -> None:
    if version.version_type not in {"AI_GENERATED", "REGENERATED"}:
        return
    if version.pdf_storage_path:
        try:
            resolve_report_pdf(version, report)
            return
        except (ValueError, FileNotFoundError):
            pass
    try:
        output_path = create_report_pdf(report, version)
        version.pdf_storage_path = str(output_path.resolve())
        db.commit()
        db.refresh(version)
    except Exception as error:
        db.rollback()
        # Avoid logging patient data or report content.
        logger.error("PDF generation failed for report %s (%s)", report.id, type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail="The report was saved, but its PDF is temporarily unavailable. Retry the request.",
        ) from error


@router.post(
    "/generate/{prediction_id}",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_report(
    prediction_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_patient(current_user)
    try:
        report, version = generate_or_get_patient_report(
            db, user_id=current_user.id, prediction_id=prediction_id
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ReportValidationFailure as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except ReportGenerationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    _ensure_generated_pdf(db, report, version)
    return _serialize_report(report)


@router.get("/my-reports", response_model=list[ReportResponse])
def get_my_reports(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_patient(current_user)
    patient = _get_patient(db, current_user)
    reports = db.scalars(
        select(Report)
        .where(Report.patient_id == patient.id)
        .options(selectinload(Report.versions))
        .order_by(Report.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [_serialize_report(report) for report in reports]


@router.get("/{report_id}", response_model=ReportResponse)
def get_report(
    report_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_patient(current_user)
    patient = _get_patient(db, current_user)
    return _serialize_report(_owned_report(db, patient.id, report_id))


@router.get("/{report_id}/pdf")
def download_report_pdf(
    report_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_patient(current_user)
    patient = _get_patient(db, current_user)
    report = _owned_report(db, patient.id, report_id)
    if not report.versions:
        raise HTTPException(status_code=404, detail="Report version not found.")
    version = max(report.versions, key=lambda item: item.version_number)
    _ensure_generated_pdf(db, report, version)
    try:
        path = resolve_report_pdf(version, report)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="Report PDF is not available.") from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail="Report PDF storage validation failed.") from error
    return FileResponse(
        path=path,
        media_type="application/pdf",
        filename=f"retinacare_report_{report.id.hex}_v{version.version_number}.pdf",
    )
