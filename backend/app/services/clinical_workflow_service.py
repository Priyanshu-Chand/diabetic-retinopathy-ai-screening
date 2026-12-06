from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, selectinload

from backend.app.models.clinical_workflow import DoctorCarePlan, DoctorPatientAccess, DoctorReview
from backend.app.models.patient import Patient
from backend.app.models.prediction import Prediction
from backend.app.models.report import Report
from backend.app.models.retinal_image import RetinalImage
from backend.app.models.user import User
from backend.app.services.dr_interpretation_service import REVIEW_PRIORITY_BY_GRADE, interpret_prediction


PRIORITY_GRADES = {priority: grade for grade, priority in REVIEW_PRIORITY_BY_GRADE.items()}


def authorized_screening_query(doctor: User, prediction_id: UUID | None = None):
    query = (
        select(Prediction, RetinalImage, Patient)
        .join(RetinalImage, RetinalImage.id == Prediction.retinal_image_id)
        .join(Patient, Patient.id == RetinalImage.patient_id)
        .join(
            DoctorPatientAccess,
            and_(
                DoctorPatientAccess.patient_id == Patient.id,
                DoctorPatientAccess.doctor_user_id == doctor.id,
                DoctorPatientAccess.revoked_at.is_(None),
            ),
        )
    )
    if prediction_id is not None:
        query = query.where(Prediction.id == prediction_id)
    return query


def get_authorized_screening(db: Session, doctor: User, prediction_id: UUID):
    return db.execute(authorized_screening_query(doctor, prediction_id)).first()


def get_doctor_review_queue(
    db: Session,
    doctor: User,
    *,
    review_status: str | None,
    grade: int | None,
    priority: str | None,
    date_from: date | None,
    date_to: date | None,
    skip: int,
    limit: int,
):
    base = authorized_screening_query(doctor).where(Prediction.status.in_(["COMPLETED", "FAILED"]))
    if review_status:
        base = base.where(Prediction.review_status == review_status)
    if grade is not None:
        base = base.where(Prediction.predicted_grade == grade)
    if priority:
        target_grade = PRIORITY_GRADES[priority]
        if priority == "HIGH":
            base = base.where((Prediction.predicted_grade == target_grade) | Prediction.predicted_grade.is_(None))
        else:
            base = base.where(Prediction.predicted_grade == target_grade)
    if date_from:
        base = base.where(Prediction.created_at >= datetime.combine(date_from, time.min, tzinfo=timezone.utc))
    if date_to:
        base = base.where(Prediction.created_at < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc))

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.add_columns(Report.status.label("report_status"))
        .outerjoin(Report, and_(Report.prediction_id == Prediction.id, Report.patient_id == Patient.id))
        .order_by(Prediction.created_at.desc(), Prediction.id)
        .offset(skip)
        .limit(limit)
    ).all()
    records = []
    for prediction, image, patient, report_status in rows:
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
        records.append({
            "prediction_id": prediction.id,
            "patient_reference": patient.patient_code,
            "screening_date": prediction.created_at,
            "eye_side": image.eye_side,
            "ai_predicted_grade": prediction.predicted_grade,
            "severity_label": interpretation["severity_label"],
            "review_priority": interpretation["review_priority"],
            "review_status": prediction.review_status,
            "report_status": report_status,
        })
    return total, records


def get_review_history(db: Session, prediction_id: UUID) -> list[dict]:
    rows = db.execute(
        select(DoctorReview, User.full_name)
        .join(User, User.id == DoctorReview.doctor_user_id)
        .where(DoctorReview.prediction_id == prediction_id)
        .order_by(DoctorReview.created_at.asc(), DoctorReview.id.asc())
    ).all()
    return [
        {
            "id": review.id,
            "doctor_user_id": review.doctor_user_id,
            "doctor_name": name,
            "review_status": review.review_status,
            "doctor_assessed_grade": review.doctor_assessed_grade,
            "review_notes": review.review_notes,
            "patient_visible_summary": review.patient_visible_summary,
            "created_at": review.created_at,
        }
        for review, name in rows
    ]


def get_care_plans_for_prediction(db: Session, prediction_id: UUID) -> list[dict]:
    rows = db.execute(
        select(DoctorCarePlan, User.full_name)
        .join(User, User.id == DoctorCarePlan.doctor_user_id)
        .where(DoctorCarePlan.prediction_id == prediction_id)
        .order_by(DoctorCarePlan.approved_at.desc(), DoctorCarePlan.id)
    ).all()
    return [
        {
            "id": plan.id,
            "patient_id": plan.patient_id,
            "prediction_id": plan.prediction_id,
            "assessment_summary": plan.assessment_summary,
            "follow_up_recommendation": plan.follow_up_recommendation,
            "general_care_instructions": plan.general_care_instructions,
            "follow_up_date": plan.follow_up_date,
            "doctor_name": name,
            "approved_at": plan.approved_at,
        }
        for plan, name in rows
    ]


def serialize_latest_report(db: Session, patient_id: UUID, prediction_id: UUID) -> dict | None:
    report = db.scalar(
        select(Report)
        .where(Report.patient_id == patient_id, Report.prediction_id == prediction_id)
        .options(selectinload(Report.versions))
    )
    if report is None:
        return None
    versions = sorted(report.versions, key=lambda item: item.version_number)
    version = versions[-1] if versions else None
    return {
        "id": report.id,
        "title": report.title,
        "status": report.status,
        "created_at": report.created_at,
        "version_number": version.version_number if version else None,
        "version_type": version.version_type if version else None,
        "structured_findings": version.structured_findings if version else None,
        "cited_sources": version.cited_sources if version else None,
        "pdf_available": bool(version and version.pdf_storage_path),
    }


def create_review(db: Session, doctor: User, prediction: Prediction, values) -> DoctorReview:
    review = DoctorReview(
        prediction_id=prediction.id,
        doctor_user_id=doctor.id,
        review_status=values.review_status,
        doctor_assessed_grade=values.doctor_assessed_grade,
        review_notes=values.review_notes or "",
        patient_visible_summary=values.patient_visible_summary,
    )
    # These legacy columns remain a latest-review index. The original AI
    # predicted_grade and class_probabilities are deliberately never changed.
    prediction.review_status = values.review_status
    prediction.reviewed_grade = values.doctor_assessed_grade if values.review_status == "REVIEWED" else None
    prediction.reviewed_by_user_id = doctor.id
    prediction.review_notes = values.review_notes or ""
    prediction.reviewed_at = datetime.now(timezone.utc) if values.review_status == "REVIEWED" else None
    db.add(review)
    db.add(prediction)
    try:
        db.commit()
        db.refresh(review)
    except Exception:
        db.rollback()
        raise
    return review


def create_care_plan(db: Session, doctor: User, patient_id: UUID, prediction_id: UUID, values) -> DoctorCarePlan:
    plan = DoctorCarePlan(
        patient_id=patient_id,
        prediction_id=prediction_id,
        doctor_user_id=doctor.id,
        assessment_summary=values.assessment_summary,
        follow_up_recommendation=values.follow_up_recommendation,
        general_care_instructions=values.general_care_instructions,
        follow_up_date=values.follow_up_date,
    )
    db.add(plan)
    try:
        db.commit()
        db.refresh(plan)
    except Exception:
        db.rollback()
        raise
    return plan


def get_patient_review_summaries(db: Session, patient_id: UUID) -> list[dict]:
    rows = db.execute(
        select(DoctorReview, Prediction, User.full_name)
        .join(Prediction, Prediction.id == DoctorReview.prediction_id)
        .join(RetinalImage, RetinalImage.id == Prediction.retinal_image_id)
        .join(User, User.id == DoctorReview.doctor_user_id)
        .where(RetinalImage.patient_id == patient_id)
        .order_by(DoctorReview.created_at.desc(), DoctorReview.id.desc())
    ).all()
    latest: dict[UUID, dict] = {}
    for review, prediction, doctor_name in rows:
        if prediction.id in latest:
            continue
        latest[prediction.id] = {
            "prediction_id": prediction.id,
            "review_status": prediction.review_status,
            "doctor_assessed_grade": review.doctor_assessed_grade if review.review_status == "REVIEWED" else None,
            "patient_visible_summary": review.patient_visible_summary if review.review_status == "REVIEWED" else None,
            "doctor_name": doctor_name if review.review_status == "REVIEWED" and review.patient_visible_summary else None,
            "reviewed_at": review.created_at if review.review_status == "REVIEWED" else None,
        }
    return list(latest.values())


def get_patient_care_plans(db: Session, patient_id: UUID) -> list[dict]:
    rows = db.execute(
        select(DoctorCarePlan, User.full_name, Patient.patient_code)
        .join(User, User.id == DoctorCarePlan.doctor_user_id)
        .join(Patient, Patient.id == DoctorCarePlan.patient_id)
        .where(DoctorCarePlan.patient_id == patient_id)
        .order_by(DoctorCarePlan.approved_at.desc(), DoctorCarePlan.id)
    ).all()
    return [
        {
            "id": plan.id,
            "prediction_id": plan.prediction_id,
            "patient_reference": patient_code,
            "assessment_summary": plan.assessment_summary,
            "follow_up_recommendation": plan.follow_up_recommendation,
            "general_care_instructions": plan.general_care_instructions,
            "follow_up_date": plan.follow_up_date,
            "doctor_name": doctor_name,
            "approved_at": plan.approved_at,
        }
        for plan, doctor_name, patient_code in rows
    ]
