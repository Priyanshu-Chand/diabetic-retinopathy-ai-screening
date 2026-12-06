from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.dependencies import get_current_user
from backend.app.database.session import get_db
from backend.app.models.clinical_workflow import DoctorPatientAccess
from backend.app.models.patient import Patient
from backend.app.models.user import User
from backend.app.schemas.clinical_workflow import (
    ClinicalAccessGrantCreate,
    ClinicalAccessGrantResponse,
    ClinicalAccessOptionsResponse,
)


router = APIRouter(prefix="/clinical-access", tags=["Clinical Access Administration"])


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    return user


@router.get("/options", response_model=ClinicalAccessOptionsResponse)
def access_options(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    doctors = db.scalars(select(User).where(User.role == "DOCTOR", User.is_active.is_(True)).order_by(User.full_name)).all()
    patients = db.execute(
        select(Patient, User.full_name, User.email)
        .join(User, User.id == Patient.user_id)
        .where(User.is_active.is_(True))
        .order_by(Patient.patient_code)
    ).all()
    return {
        "doctors": [{"doctor_user_id": doctor.id, "doctor_name": doctor.full_name, "doctor_email": doctor.email} for doctor in doctors],
        "patients": [
            {"patient_id": patient.id, "patient_reference": patient.patient_code, "patient_name": name, "patient_email": email}
            for patient, name, email in patients
        ],
    }


def _serialize_grant(db: Session, grant: DoctorPatientAccess) -> dict:
    doctor = db.get(User, grant.doctor_user_id)
    patient = db.get(Patient, grant.patient_id)
    return {
        "id": grant.id,
        "doctor_user_id": grant.doctor_user_id,
        "patient_id": grant.patient_id,
        "granted_by_admin_user_id": grant.granted_by_admin_user_id,
        "grant_reason": grant.grant_reason,
        "granted_at": grant.granted_at,
        "revoked_by_admin_user_id": grant.revoked_by_admin_user_id,
        "revoked_at": grant.revoked_at,
        "doctor_name": doctor.full_name if doctor else "Inactive account",
        "patient_reference": patient.patient_code if patient else "Unavailable",
    }


@router.get("/grants", response_model=list[ClinicalAccessGrantResponse])
def list_grants(
    include_revoked: bool = Query(default=False),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = select(DoctorPatientAccess).order_by(DoctorPatientAccess.granted_at.desc())
    if not include_revoked:
        query = query.where(DoctorPatientAccess.revoked_at.is_(None))
    grants = db.scalars(query).all()
    return [_serialize_grant(db, grant) for grant in grants]


@router.post("/grants", response_model=ClinicalAccessGrantResponse, status_code=status.HTTP_201_CREATED)
def grant_access(
    values: ClinicalAccessGrantCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    doctor = db.scalar(select(User).where(User.id == values.doctor_user_id, User.role == "DOCTOR", User.is_active.is_(True)))
    if doctor is None:
        raise HTTPException(status_code=404, detail="Active doctor account not found.")
    patient = db.get(Patient, values.patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient profile not found.")
    active = db.scalar(
        select(DoctorPatientAccess).where(
            DoctorPatientAccess.doctor_user_id == doctor.id,
            DoctorPatientAccess.patient_id == patient.id,
            DoctorPatientAccess.revoked_at.is_(None),
        )
    )
    if active:
        raise HTTPException(status_code=409, detail="This doctor already has active access to the patient.")

    grant = DoctorPatientAccess(
        doctor_user_id=doctor.id,
        patient_id=patient.id,
        granted_by_admin_user_id=admin.id,
        grant_reason=values.grant_reason,
    )
    db.add(grant)
    try:
        db.commit()
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="The access grant could not be saved.") from error
    db.refresh(grant)
    return _serialize_grant(db, grant)


@router.delete("/grants/{grant_id}", response_model=ClinicalAccessGrantResponse)
def revoke_access(
    grant_id: UUID,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    grant = db.get(DoctorPatientAccess, grant_id)
    if grant is None:
        raise HTTPException(status_code=404, detail="Access grant not found.")
    if grant.revoked_at is None:
        grant.revoked_at = datetime.now(timezone.utc)
        grant.revoked_by_admin_user_id = admin.id
        db.commit()
        db.refresh(grant)
    return _serialize_grant(db, grant)
