"""API guard checks; require the backend runtime dependencies to be installed."""

import os
import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from uuid import uuid4


API_AVAILABLE = all(
    find_spec(module) is not None
    for module in ("fastapi", "sqlalchemy", "pydantic", "pydantic_settings", "jwt", "pgvector")
)

if API_AVAILABLE:
    os.environ.setdefault("DATABASE_URL", "sqlite:///./retinacare-test.db")
    os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-at-least-thirty-two-characters")
    try:
        from fastapi.testclient import TestClient
        from backend.app.core.dependencies import get_current_user
        from backend.app.main import app
    except Exception:
        API_AVAILABLE = False


@unittest.skipUnless(API_AVAILABLE, "FastAPI backend dependencies are not installed")
class KnowledgeApiAccessTests(unittest.TestCase):
    def setUp(self):
        self.user = SimpleNamespace(id=uuid4(), role="PATIENT", is_active=True)
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()

    def test_patient_cannot_list_or_search_knowledge_documents(self):
        listing = self.client.get("/knowledge")
        search = self.client.post("/knowledge/search", json={"query": "screening"})
        self.assertEqual(listing.status_code, 403)
        self.assertEqual(search.status_code, 403)

    def test_unauthenticated_knowledge_access_is_denied(self):
        app.dependency_overrides.clear()
        response = self.client.get("/knowledge")
        self.assertIn(response.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
