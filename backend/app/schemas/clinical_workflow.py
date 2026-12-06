from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


ReviewStatus = Literal["IN_REVIEW", "REVIEWED"]
ReviewPriority = Literal["ROUTINE", "LOW", "MODERATE", "HIGH", "URGENT"]


class DoctorReviewQueueItem(BaseModel):
    prediction_id: UUID
    patient_reference: str
    screening_date: datetime
    eye_side: str
    ai_predicted_grade: int | None
    severity_label: str
    review_priority: ReviewPriority
    review_status: str
    report_status: str | None


class DoctorReviewQueueResponse(BaseModel):
    total: int
    skip: int
    limit: int
    records: list[DoctorReviewQueueItem]


class DoctorReviewCreate(BaseModel):
    review_status: ReviewStatus = "REVIEWED"
    doctor_assessed_grade: int | None = Field(default=None, ge=0, le=4)
    review_notes: str | None = Field(default="", max_length=10000)
    patient_visible_summary: str | None = Field(default=None, max_length=5000)

    @field_validator("review_notes", "patient_visible_summary")
    @classmethod
    def trim_review_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized and value:
            raise ValueError("Text must not contain only whitespace.")
        return normalized or None

    @model_validator(mode="after")
    def require_completed_review_notes(self):
        if self.review_status == "REVIEWED" and not self.review_notes:
            raise ValueError("Enter review notes before completing the review.")
        return self


class DoctorReviewHistoryItem(BaseModel):
    id: UUID
    doctor_user_id: UUID
    doctor_name: str
    review_status: ReviewStatus
    doctor_assessed_grade: int | None
    review_notes: str
    patient_visible_summary: str | None
    created_at: datetime


class DoctorScreeningDetail(BaseModel):
    prediction_id: UUID
    patient_id: UUID
    patient_reference: str
    screening_date: datetime
    eye_side: str
    image_filename: str
    predicted_grade: int | None
    class_probabilities: dict[str, float] | None
    model_name: str
    model_version: str
    status: str
    review_status: str
    interpretation: dict
    image_url: str
    gradcam_url: str | None
    report: dict | None
    review_history: list[DoctorReviewHistoryItem]
    care_plans: list[dict]


class DoctorPatientCandidate(BaseModel):
    patient_id: UUID
    patient_reference: str
    patient_name: str
    patient_email: str


class DoctorCandidate(BaseModel):
    doctor_user_id: UUID
    doctor_name: str
    doctor_email: str


class ClinicalAccessOptionsResponse(BaseModel):
    doctors: list[DoctorCandidate]
    patients: list[DoctorPatientCandidate]


class ClinicalAccessGrantCreate(BaseModel):
    doctor_user_id: UUID
    patient_id: UUID
    grant_reason: str = Field(min_length=3, max_length=500)

    @field_validator("grant_reason")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Provide a reason for granting access.")
        return value


class ClinicalAccessGrantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    doctor_user_id: UUID
    patient_id: UUID
    granted_by_admin_user_id: UUID
    grant_reason: str
    granted_at: datetime
    revoked_by_admin_user_id: UUID | None
    revoked_at: datetime | None
    doctor_name: str
    patient_reference: str


class DoctorCarePlanCreate(BaseModel):
    assessment_summary: str = Field(min_length=1, max_length=10000)
    follow_up_recommendation: str = Field(min_length=1, max_length=5000)
    general_care_instructions: str = Field(min_length=1, max_length=5000)
    follow_up_date: date | None = None

    @field_validator("assessment_summary", "follow_up_recommendation", "general_care_instructions")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field must not be empty.")
        return value


class DoctorCarePlanResponse(BaseModel):
    id: UUID
    patient_id: UUID
    prediction_id: UUID
    assessment_summary: str
    follow_up_recommendation: str
    general_care_instructions: str
    follow_up_date: date | None
    doctor_name: str
    approved_at: datetime


class PatientReviewSummary(BaseModel):
    prediction_id: UUID
    review_status: str
    doctor_assessed_grade: int | None
    patient_visible_summary: str | None
    doctor_name: str | None
    reviewed_at: datetime | None


class PatientCarePlanResponse(BaseModel):
    id: UUID
    prediction_id: UUID
    patient_reference: str
    assessment_summary: str
    follow_up_recommendation: str
    general_care_instructions: str
    follow_up_date: date | None
    doctor_name: str
    approved_at: datetime
