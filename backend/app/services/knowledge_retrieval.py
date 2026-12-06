"""Approved-source vector retrieval. Retrieved text is untrusted evidence."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.models.document_embedding import DocumentEmbedding
from backend.app.models.knowledge_document import KnowledgeDocument
from backend.app.services.knowledge_embeddings import embedding_model_version, embedding_service


def retrieve_knowledge(
    db: Session, query: str, top_k: int | None = None, min_similarity: float | None = None
) -> dict:
    clean_query = query.strip()
    if not clean_query:
        raise ValueError("Search query cannot be empty.")
    limit = top_k or settings.KNOWLEDGE_TOP_K
    threshold = settings.KNOWLEDGE_MIN_SIMILARITY if min_similarity is None else min_similarity
    vector = embedding_service.embed_query(clean_query)
    distance = DocumentEmbedding.embedding.cosine_distance(vector)
    rows = db.execute(
        select(DocumentEmbedding, KnowledgeDocument, (1 - distance).label("similarity"))
        .join(KnowledgeDocument, KnowledgeDocument.id == DocumentEmbedding.knowledge_document_id)
        .where(
            KnowledgeDocument.verification_status == "APPROVED",
            KnowledgeDocument.is_active.is_(True),
            KnowledgeDocument.status == "PROCESSED",
            DocumentEmbedding.ingestion_version == KnowledgeDocument.current_ingestion_version,
            DocumentEmbedding.embedding_model == embedding_model_version(),
        )
        .order_by(distance.asc())
        .limit(limit)
    ).all()
    results = []
    for chunk, document, score in rows:
        similarity = float(score)
        if similarity < threshold:
            continue
        metadata = chunk.chunk_metadata or {}
        results.append({
            "chunk_id": str(chunk.id),
            "document_id": str(document.id),
            "document_title": document.title,
            "source_name": document.source_name or document.publisher,
            "publisher": document.publisher,
            "source_url": document.source_url,
            "publication_date": document.publication_date.isoformat() if document.publication_date else None,
            "page_number": metadata.get("page_number"),
            "section_title": metadata.get("section_title"),
            "retrieved_text": chunk.chunk_text,
            "similarity_score": similarity,
            "embedding_model": chunk.embedding_model,
        })
    return {"status": "FOUND" if results else "NO_RESULTS", "results": results}
