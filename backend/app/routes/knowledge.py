"""Admin-only medical reference management and retrieval endpoints."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.dependencies import get_current_user
from backend.app.database.session import get_db
from backend.app.models.knowledge_document import KnowledgeDocument
from backend.app.models.user import User
from backend.app.schemas.knowledge import (
    KnowledgeDocumentResponse, KnowledgeSearchRequest, KnowledgeSearchResponse,
)
from backend.app.services.knowledge_embeddings import EmbeddingServiceError
from backend.app.services.knowledge_extraction import DocumentExtractionError, validate_document
from backend.app.services.knowledge_ingestion import (
    DuplicateKnowledgeDocument, persist_upload, process_document, reprocess_document,
)
from backend.app.services.knowledge_retrieval import retrieve_knowledge


router = APIRouter(prefix="/knowledge", tags=["Medical Knowledge"])
DOCUMENT_TYPES = {"GUIDELINE", "RESEARCH_PAPER", "MEDICAL_REFERENCE", "OTHER"}


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access is required.")
    return current_user


@router.post("/upload", response_model=KnowledgeDocumentResponse, status_code=status.HTTP_201_CREATED)
def upload_knowledge_document(
    title: str = Form(min_length=1, max_length=500),
    document_type: str = Form(...),
    source_name: str | None = Form(default=None, max_length=255),
    source_url: str | None = Form(default=None, max_length=1000),
    publication_date: date | None = Form(default=None),
    document_version: str | None = Form(default=None, max_length=100),
    description: str | None = Form(default=None),
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if document_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported medical document type.")
    content = file.file.read(settings.KNOWLEDGE_MAX_UPLOAD_BYTES + 1)
    try:
        extension = validate_document(file.filename or "", content, settings.KNOWLEDGE_MAX_UPLOAD_BYTES)
    except DocumentExtractionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    try:
        document = persist_upload(
            db, content=content, extension=extension, title=title.strip(), source_name=source_name,
            document_type=document_type, source_url=source_url, publication_date=publication_date,
            document_version=document_version, description=description, uploaded_by_user_id=admin.id,
        )
    except DuplicateKnowledgeDocument as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    try:
        return process_document(db, document, content, extension)
    except DocumentExtractionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        # No document text or provider credentials are returned to callers.
        raise HTTPException(status_code=503, detail="The knowledge document could not be processed.") from error


@router.get("", response_model=list[KnowledgeDocumentResponse])
def list_knowledge_documents(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(KnowledgeDocument).order_by(KnowledgeDocument.created_at.desc()).offset(offset).limit(limit)
    ).all()


@router.get("/{document_id}", response_model=KnowledgeDocumentResponse)
def get_knowledge_document(
    document_id: UUID, _admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    document = db.get(KnowledgeDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found.")
    return document


@router.post("/{document_id}/approve", response_model=KnowledgeDocumentResponse)
def approve_knowledge_document(
    document_id: UUID, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    document = db.get(KnowledgeDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found.")
    if document.status != "PROCESSED" or document.current_ingestion_version < 1:
        raise HTTPException(status_code=409, detail="Only successfully processed documents can be approved.")
    document.verification_status = "APPROVED"
    document.is_active = True
    db.commit()
    db.refresh(document)
    return document


@router.post("/{document_id}/reprocess", response_model=KnowledgeDocumentResponse)
def reprocess_knowledge_document(
    document_id: UUID, _admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    document = db.get(KnowledgeDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found.")
    try:
        return reprocess_document(db, document)
    except (ValueError, EmbeddingServiceError) as error:
        raise HTTPException(status_code=503, detail="The knowledge document could not be reprocessed.") from error


@router.delete("/{document_id}", response_model=KnowledgeDocumentResponse)
def archive_knowledge_document(
    document_id: UUID, _admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    document = db.get(KnowledgeDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found.")
    document.is_active = False
    document.status = "ARCHIVED"
    db.commit()
    db.refresh(document)
    return document


@router.post("/search", response_model=KnowledgeSearchResponse)
def search_knowledge(
    request: KnowledgeSearchRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        return retrieve_knowledge(db, request.query, request.top_k)
    except EmbeddingServiceError as error:
        raise HTTPException(status_code=503, detail="Knowledge search is not available.") from error
