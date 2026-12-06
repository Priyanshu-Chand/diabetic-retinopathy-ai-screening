
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.core.dependencies import get_current_user
from backend.app.models.user import User
from backend.app.schemas.patient import (
    PatientProfileUpdate,
    PatientProfileResponse
)
from backend.app.services.patient_service import (
    get_patient_profile,
    update_patient_profile
)
from backend.app.database.session import get_db
from backend.app.schemas.clinical_workflow import PatientCarePlanResponse, PatientReviewSummary
from backend.app.services.clinical_workflow_service import get_patient_care_plans, get_patient_review_summaries

from sqlalchemy.orm import Session


router = APIRouter(
    prefix="/patients",
    tags=["Patients"]
)


@router.get(
    "/me",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_200_OK
)
def read_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        return get_patient_profile(
            db,
            current_user.id
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error)
        )


@router.patch(
    "/me",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_200_OK
)
def update_my_profile(
    profile_data: PatientProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        return update_patient_profile(
            db,
            current_user.id,
            profile_data
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error)
        )


def require_patient(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "PATIENT":
        raise HTTPException(status_code=403, detail="Patient access is required.")
    return current_user


@router.get("/me/reviews", response_model=list[PatientReviewSummary])
def read_my_review_summaries(
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    try:
        patient = get_patient_profile(db, current_user.id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    # This response intentionally contains only the explicitly patient-visible
    # summary, doctor-assessed grade, status and timestamp. Private review notes
    # are not returned to patients.
    return get_patient_review_summaries(db, patient.id)


@router.get("/me/care-plans", response_model=list[PatientCarePlanResponse])
def read_my_care_plans(
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    try:
        patient = get_patient_profile(db, current_user.id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return get_patient_care_plans(db, patient.id)
