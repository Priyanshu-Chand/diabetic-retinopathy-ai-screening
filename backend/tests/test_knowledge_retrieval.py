import os
import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4


BACKEND_AVAILABLE = all(
    find_spec(module) is not None
    for module in ("sqlalchemy", "pydantic_settings", "pgvector")
)
if BACKEND_AVAILABLE:
    os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost/test")
    os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-at-least-thirty-two-characters")
    try:
        from backend.app.services.knowledge_retrieval import retrieve_knowledge
    except Exception:
        BACKEND_AVAILABLE = False


@unittest.skipUnless(BACKEND_AVAILABLE, "Backend database dependencies are not installed")
class KnowledgeRetrievalTests(unittest.TestCase):
    def test_returns_real_chunk_and_citation_metadata(self):
        chunk = SimpleNamespace(
            id=uuid4(), chunk_text="Screening recommendation text", chunk_metadata={"page_number": 7, "section_title": "Screening"},
            embedding_model="gemini-embedding-2:384",
        )
        document = SimpleNamespace(
            id=uuid4(), title="Guideline", source_name="Eye Society", publisher="Eye Society",
            source_url="https://example.test/guideline", publication_date=None,
        )

        class Result:
            def all(self):
                return [(chunk, document, 0.82)]

        db = SimpleNamespace(execute=lambda statement: Result())
        with patch("backend.app.services.knowledge_retrieval.embedding_service.embed_query", return_value=[0.1] * 384):
            result = retrieve_knowledge(db, "screening", top_k=3, min_similarity=0.5)
        self.assertEqual(result["status"], "FOUND")
        citation = result["results"][0]
        self.assertEqual(citation["retrieved_text"], chunk.chunk_text)
        self.assertEqual(citation["page_number"], 7)
        self.assertEqual(citation["source_name"], "Eye Society")

    def test_returns_empty_status_without_fabricated_passages(self):
        class Result:
            def all(self):
                return []

        db = SimpleNamespace(execute=lambda statement: Result())
        with patch("backend.app.services.knowledge_retrieval.embedding_service.embed_query", return_value=[0.1] * 384):
            result = retrieve_knowledge(db, "no match")
        self.assertEqual(result, {"status": "NO_RESULTS", "results": []})


if __name__ == "__main__":
    unittest.main()
