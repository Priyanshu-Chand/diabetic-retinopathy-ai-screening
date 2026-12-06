from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_engine.explainability.gradcam import GRADCAM_STORAGE_DIR
from backend.app.core.dependencies import get_current_user
from backend.app.database.session import get_db
from backend.app.models.patient import Patient
from backend.app.models.prediction import Prediction
from backend.app.models.retinal_image import RetinalImage
from backend.app.models.user import User
from backend.app.schemas.clinical_workflow import (
    DoctorCarePlanCreate,
    DoctorCarePlanResponse,
    DoctorReviewCreate,
    DoctorReviewHistoryItem,
    DoctorReviewQueueResponse,
    DoctorScreeningDetail,
)
from backend.app.services.clinical_workflow_service import (
    create_care_plan,
    create_review,
    get_authorized_screening,
    get_care_plans_for_prediction,
    get_doctor_review_queue,
    get_review_history,
    serialize_latest_report,
)
from backend.app.services.dr_interpretation_service import interpret_prediction
from backend.app.services.image_storage import IMAGE_STORAGE_DIR


router = APIRouter(prefix="/doctor/reviews", tags=["Doctor Clinical Review"])


def require_doctor(user: User = Depends(get_current_user)) -> User:
    if user.role != "DOCTOR":
        raise HTTPException(status_code=403, detail="Doctor access is required.")
    return user


def _authorized_or_404(db: Session, doctor: User, prediction_id: UUID):
    row = get_authorized_screening(db, doctor, prediction_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Screening record not found or access is not granted.")
    return row


@router.get("", response_model=DoctorReviewQueueResponse)
def list_review_queue(
    review_status: str | None = Query(default=None, pattern="^(UNREVIEWED|IN_REVIEW|REVIEWED|NOT_REQUIRED)$"),
    grade: int | None = Query(default=None, ge=0, le=4),
    priority: str | None = Query(default=None, pattern="^(ROUTINE|LOW|MODERATE|HIGH|URGENT)$"),
    date_from: date | None = None,
    date_to: date | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=100),
    doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must be on or before date_to.")
    total, records = get_doctor_review_queue(
        db,
        doctor,
        review_status=review_status,
        grade=grade,
        priority=priority,
        date_from=date_from,
        date_to=date_to,
        skip=skip,
        limit=limit,
    )
    return {"total": total, "skip": skip, "limit": limit, "records": records}


@router.get("/{prediction_id}", response_model=DoctorScreeningDetail)
def get_review_detail(
    prediction_id: UUID,
    doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    prediction, image, patient = _authorized_or_404(db, doctor, prediction_id)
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
    return {
        "prediction_id": prediction.id,
        "patient_id": patient.id,
        "patient_reference": patient.patient_code,
        "screening_date": prediction.created_at,
        "eye_side": image.eye_side,
        "image_filename": image.original_filename,
        "predicted_grade": prediction.predicted_grade,
        "class_probabilities": prediction.class_probabilities,
        "model_name": prediction.model_name,
        "model_version": prediction.model_version,
        "status": prediction.status,
        "review_status": prediction.review_status,
        "interpretation": interpretation,
        "image_url": f"/doctor/reviews/{prediction.id}/image",
        "gradcam_url": f"/doctor/reviews/{prediction.id}/gradcam" if prediction.gradcam_path else None,
        "report": serialize_latest_report(db, patient.id, prediction.id),
        "review_history": get_review_history(db, prediction.id),
        "care_plans": get_care_plans_for_prediction(db, prediction.id),
    }


def _authorized_file(path_value: str, storage_root: Path, label: str) -> Path:
    root = storage_root.resolve()
    path = Path(path_value).resolve()
    if not path.is_relative_to(root):
        raise HTTPException(status_code=400, detail=f"Invalid {label} storage location.")
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"{label.capitalize()} file not found.")
    return path


@router.get("/{prediction_id}/image")
def get_review_image(
    prediction_id: UUID,
    doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    prediction, image, _patient = _authorized_or_404(db, doctor, prediction_id)
    path = _authorized_file(image.storage_path, IMAGE_STORAGE_DIR, "retinal image")
    return FileResponse(path, media_type=image.content_type, filename=image.original_filename)


@router.get("/{prediction_id}/gradcam")
def get_review_gradcam(
    prediction_id: UUID,
    doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    prediction, _image, _patient = _authorized_or_404(db, doctor, prediction_id)
    if not prediction.gradcam_path:
        raise HTTPException(status_code=404, detail="Grad-CAM is not available for this screening.")
    path = _authorized_file(prediction.gradcam_path, GRADCAM_STORAGE_DIR, "Grad-CAM")
    return FileResponse(path, media_type="image/png", filename=f"gradcam_{prediction_id}.png")


@router.post("/{prediction_id}/reviews", response_model=DoctorReviewHistoryItem, status_code=201)
def submit_review(
    prediction_id: UUID,
    values: DoctorReviewCreate,
    doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    prediction, _image, _patient = _authorized_or_404(db, doctor, prediction_id)
    if prediction.status not in {"COMPLETED", "FAILED"}:
        raise HTTPException(status_code=409, detail="This screening is not ready for clinical review.")
    review = create_review(db, doctor, prediction, values)
    return {
        "id": review.id,
        "doctor_user_id": doctor.id,
        "doctor_name": doctor.full_name,
        "review_status": review.review_status,
        "doctor_assessed_grade": review.doctor_assessed_grade,
        "review_notes": review.review_notes,
        "patient_visible_summary": review.patient_visible_summary,
        "created_at": review.created_at,
    }


@router.post("/{prediction_id}/care-plans", response_model=DoctorCarePlanResponse, status_code=201)
def add_care_plan(
    prediction_id: UUID,
    values: DoctorCarePlanCreate,
    doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    _prediction, _image, patient = _authorized_or_404(db, doctor, prediction_id)
    plan = create_care_plan(db, doctor, patient.id, prediction_id, values)
    return {
        "id": plan.id,
        "prediction_id": plan.prediction_id,
        "patient_reference": patient.patient_code,
        "assessment_summary": plan.assessment_summary,
        "follow_up_recommendation": plan.follow_up_recommendation,
        "general_care_instructions": plan.general_care_instructions,
        "follow_up_date": plan.follow_up_date,
        "doctor_name": doctor.full_name,
        "approved_at": plan.approved_at,
    }
