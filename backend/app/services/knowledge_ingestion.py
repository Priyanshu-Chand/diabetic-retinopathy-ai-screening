"""Versioned ingestion with atomic activation and private source storage."""

import hashlib
import os
import uuid
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.core.config import BASE_DIR, settings
from backend.app.models.document_embedding import DocumentEmbedding
from backend.app.models.knowledge_document import KnowledgeDocument
from backend.app.services.knowledge_embeddings import embedding_model_version, embedding_service
from backend.app.services.knowledge_extraction import (
    DocumentExtractionError, chunk_sections, extract_document,
)


class DuplicateKnowledgeDocument(ValueError):
    pass


def storage_directory() -> Path:
    path = Path(settings.KNOWLEDGE_STORAGE_DIR)
    return path if path.is_absolute() else BASE_DIR / path


def persist_upload(
    db: Session, *, content: bytes, extension: str, title: str, source_name: str | None,
    document_type: str, source_url: str | None, publication_date, document_version: str | None,
    description: str | None, uploaded_by_user_id: uuid.UUID,
) -> KnowledgeDocument:
    checksum = hashlib.sha256(content).hexdigest()
    lock_key = int.from_bytes(bytes.fromhex(checksum[:16]), "big", signed=True)
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
    existing = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.checksum_sha256 == checksum))
    if existing is not None:
        raise DuplicateKnowledgeDocument("A document with identical content already exists.")

    document_id = uuid.uuid4()
    directory = storage_directory()
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{document_id}{extension}"
    temp_path = directory / f".{document_id}.upload"
    try:
        with temp_path.open("xb") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temp_path, destination)
        document = KnowledgeDocument(
            id=document_id, title=title, source_type=document_type, source_name=source_name,
            publisher=source_name, source_url=source_url, publication_date=publication_date,
            document_version=document_version, storage_path=str(destination),
            checksum_sha256=checksum, description=description, status="PENDING",
            uploaded_by_user_id=uploaded_by_user_id, verification_status="UNVERIFIED",
            is_active=True, current_ingestion_version=0,
        )
        db.add(document)
        db.commit()
        db.refresh(document)
        return document
    except Exception:
        db.rollback()
        temp_path.unlink(missing_ok=True)
        destination.unlink(missing_ok=True)
        raise


def process_document(db: Session, document: KnowledgeDocument, content: bytes, extension: str) -> KnowledgeDocument:
    document.status = "PROCESSING"
    db.commit()
    target_version = document.current_ingestion_version + 1
    try:
        sections = extract_document(extension, content)
        chunks = chunk_sections(sections, settings.KNOWLEDGE_CHUNK_SIZE, settings.KNOWLEDGE_CHUNK_OVERLAP)
        if not chunks:
            raise DocumentExtractionError("No readable text was found in the uploaded document.")
        vectors = [embedding_service.embed_document(document.title, chunk.text) for chunk in chunks]
        rows = [
            DocumentEmbedding(
                knowledge_document_id=document.id,
                ingestion_version=target_version,
                chunk_index=chunk.index,
                chunk_text=chunk.text,
                embedding=vector,
                embedding_model=embedding_model_version(),
                token_count=max(1, len(chunk.text.split())),
                chunk_metadata={"page_number": chunk.page_number, "section_title": chunk.section_title},
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        db.add_all(rows)
        document.current_ingestion_version = target_version
        document.status = "PROCESSED"
        document.verification_status = "UNVERIFIED"
        db.commit()
        db.refresh(document)
        return document
    except Exception:
        db.rollback()
        failed = db.get(KnowledgeDocument, document.id)
        if failed is not None:
            failed.status = "FAILED"
            db.commit()
        raise


def reprocess_document(db: Session, document: KnowledgeDocument) -> KnowledgeDocument:
    if not document.storage_path:
        raise ValueError("The source document is unavailable for reprocessing.")
    source_path = Path(document.storage_path)
    if not source_path.is_file() or source_path.parent.resolve() != storage_directory().resolve():
        raise ValueError("The source document is unavailable for reprocessing.")
    extension = source_path.suffix.lower()
    content = source_path.read_bytes()
    return process_document(db, document, content, extension)
