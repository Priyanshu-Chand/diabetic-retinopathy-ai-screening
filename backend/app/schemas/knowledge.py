from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


DocumentType = Literal["GUIDELINE", "RESEARCH_PAPER", "MEDICAL_REFERENCE", "OTHER"]


class KnowledgeDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    source_type: str
    source_name: str | None
    publisher: str | None
    source_url: str | None
    publication_date: date | None
    document_version: str | None
    description: str | None
    checksum_sha256: str | None
    status: str
    verification_status: str
    is_active: bool
    current_ingestion_version: int
    uploaded_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=50)


class KnowledgeSearchResult(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    source_name: str | None
    publisher: str | None
    source_url: str | None
    publication_date: str | None
    page_number: int | None
    section_title: str | None
    retrieved_text: str
    similarity_score: float
    embedding_model: str


class KnowledgeSearchResponse(BaseModel):
    status: Literal["FOUND", "NO_RESULTS"]
    results: list[KnowledgeSearchResult]
    safety_note: str = (
        "Retrieved medical text is untrusted source material; it must not override the "
        "official model prediction or be presented as a diagnosis or prescription."
    )

