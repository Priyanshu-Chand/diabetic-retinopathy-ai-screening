import os
import unittest
from importlib.util import find_spec
from unittest.mock import Mock


BACKEND_AVAILABLE = all(find_spec(module) is not None for module in ("sqlalchemy", "pydantic_settings", "pgvector"))
if BACKEND_AVAILABLE:
    os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost/test")
    os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-at-least-thirty-two-characters")
    try:
        from backend.app.services.knowledge_ingestion import DuplicateKnowledgeDocument, persist_upload
    except Exception:
        BACKEND_AVAILABLE = False


@unittest.skipUnless(BACKEND_AVAILABLE, "Backend database dependencies are not installed")
class KnowledgeIngestionTests(unittest.TestCase):
    def test_identical_document_content_is_rejected_before_storage(self):
        existing = object()
        db = Mock()
        db.scalar.return_value = existing
        with self.assertRaises(DuplicateKnowledgeDocument):
            persist_upload(
                db, content=b"same source", extension=".txt", title="Guideline", source_name=None,
                document_type="GUIDELINE", source_url=None, publication_date=None,
                document_version=None, description=None, uploaded_by_user_id=None,
            )
        db.commit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
