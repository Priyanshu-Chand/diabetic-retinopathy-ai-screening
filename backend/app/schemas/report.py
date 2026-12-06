from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ReportVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version_number: int
    version_type: str
    structured_findings: dict | None
    cited_sources: list[dict] | None
    created_at: datetime
    pdf_available: bool


class ReportResponse(BaseModel):
    id: UUID
    patient_id: UUID
    prediction_id: UUID
    title: str
    status: str
    created_at: datetime
    versions: list[ReportVersionResponse]

