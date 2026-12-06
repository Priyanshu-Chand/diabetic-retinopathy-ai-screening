import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.connection import Base


class DoctorPatientAccess(Base):
    """Admin-managed authorization grants for doctor access to a patient."""

    __tablename__ = "doctor_patient_access"
    __table_args__ = (
        Index(
            "uq_doctor_patient_access_active",
            "doctor_user_id",
            "patient_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
            sqlite_where=text("revoked_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doctor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    granted_by_admin_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    grant_reason: Mapped[str] = mapped_column(String(500), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    revoked_by_admin_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DoctorReview(Base):
    """Append-only event history for doctor review actions."""

    __tablename__ = "doctor_reviews"
    __table_args__ = (
        CheckConstraint(
            "review_status IN ('IN_REVIEW', 'REVIEWED')",
            name="ck_doctor_reviews_status",
        ),
        CheckConstraint(
            "doctor_assessed_grade IS NULL OR doctor_assessed_grade BETWEEN 0 AND 4",
            name="ck_doctor_reviews_grade",
        ),
        Index("ix_doctor_reviews_prediction_created", "prediction_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    prediction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("predictions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    doctor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    review_status: Mapped[str] = mapped_column(String(20), nullable=False)
    doctor_assessed_grade: Mapped[int | None] = mapped_column(nullable=True)
    review_notes: Mapped[str] = mapped_column(Text, nullable=False)
    patient_visible_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DoctorCarePlan(Base):
    """Doctor-approved non-prescription follow-up and care documentation."""

    __tablename__ = "doctor_care_plans"
    __table_args__ = (
        CheckConstraint("length(assessment_summary) > 0", name="ck_care_plan_assessment_nonempty"),
        CheckConstraint("length(follow_up_recommendation) > 0", name="ck_care_plan_followup_nonempty"),
        CheckConstraint("length(general_care_instructions) > 0", name="ck_care_plan_instructions_nonempty"),
        Index("ix_doctor_care_plans_patient_approved", "patient_id", "approved_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    prediction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("predictions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    doctor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    assessment_summary: Mapped[str] = mapped_column(Text, nullable=False)
    follow_up_recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    general_care_instructions: Mapped[str] = mapped_column(Text, nullable=False)
    follow_up_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
