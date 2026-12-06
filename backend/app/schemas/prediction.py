
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field

from backend.app.services.dr_interpretation_service import interpret_prediction


class PredictionInterpretation(BaseModel):
    prediction_id: UUID | None
    retinal_image_id: UUID | None
    requested_by_user_id: UUID | None
    predicted_grade: int | None
    severity_label: str
    patient_friendly_explanation: str
    clinical_summary: str
    recommended_next_step: str
    doctor_review_required: bool
    review_priority: Literal["ROUTINE", "LOW", "MODERATE", "HIGH", "URGENT"]
    review_reason: str
    class_scores: dict[str, float] | None
    model_name: str | None
    model_version: str | None
    image_quality_status: Literal["NOT_ASSESSED"]
    uncertainty_status: Literal["NOT_ASSESSED", "AVAILABLE_NOT_VALIDATED"]
    research_only: bool
    human_review_required: bool


class PredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    retinal_image_id: UUID
    requested_by_user_id: UUID | None

    model_name: str
    model_version: str

    predicted_grade: int | None
    confidence_score: float | None
    uncertainty_score: float | None

    class_probabilities: dict[str, float] | None
    gradcam_path: str | None

    human_review_required: bool
    status: str
    review_status: str

    reviewed_grade: int | None

    processing_started_at: datetime | None
    completed_at: datetime | None
    reviewed_at: datetime | None
    created_at: datetime

    @computed_field
    @property
    def interpretation(self) -> PredictionInterpretation:
        """Derive display/report interpretation from stored prediction data."""
        return PredictionInterpretation.model_validate(
            interpret_prediction(
                prediction_id=self.id,
                retinal_image_id=self.retinal_image_id,
                requested_by_user_id=self.requested_by_user_id,
                predicted_grade=self.predicted_grade,
                class_scores=self.class_probabilities,
                model_name=self.model_name,
                model_version=self.model_version,
                uncertainty_score=self.uncertainty_score,
                prediction_status=self.status,
            )
        )


class PredictionListResponse(BaseModel):
    total: int = Field(ge=0)
    skip: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    predictions: list[PredictionResponse]
