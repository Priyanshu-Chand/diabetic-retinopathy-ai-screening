import os
import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from uuid import uuid4


AVAILABLE = all(
    find_spec(item) is not None
    for item in ("fastapi", "sqlalchemy", "pydantic", "pydantic_settings", "jwt", "pgvector")
)
if AVAILABLE:
    os.environ.setdefault("DATABASE_URL", "sqlite:///./retinacare-report-test.db")
    os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-at-least-thirty-two-characters")
    try:
        from fastapi.testclient import TestClient
        from backend.app.core.dependencies import get_current_user
        from backend.app.database.session import get_db
        from backend.app.main import app
    except Exception:
        AVAILABLE = False


class FakeDb:
    def __init__(self, values):
        self.values = list(values)

    def scalar(self, statement):
        return self.values.pop(0)


@unittest.skipUnless(AVAILABLE, "FastAPI backend dependencies are not installed")
class ReportApiAccessTests(unittest.TestCase):
    def setUp(self):
        self.user = SimpleNamespace(id=uuid4(), is_active=True, role="PATIENT")
        self.db = FakeDb([])
        app.dependency_overrides[get_current_user] = lambda: self.user
        app.dependency_overrides[get_db] = self._db_session
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()

    def _db_session(self):
        yield self.db

    def test_report_routes_require_authentication_and_patient_role(self):
        app.dependency_overrides.clear()
        response = self.client.get(f"/reports/{uuid4()}")
        self.assertIn(response.status_code, (401, 403))
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=uuid4(), is_active=True, role="DOCTOR"
        )
        response = self.client.get("/reports/my-reports")
        self.assertEqual(response.status_code, 403)

    def test_patient_cannot_read_another_patients_report(self):
        patient = SimpleNamespace(id=uuid4(), user_id=self.user.id)
        self.db = FakeDb([patient, None])
        response = self.client.get(f"/reports/{uuid4()}")
        self.assertEqual(response.status_code, 404)

    def test_existing_prediction_and_gradcam_routes_remain_registered(self):
        route_paths = {route.path for route in app.routes}
        self.assertIn("/predictions/{image_id}", route_paths)
        self.assertIn("/predictions/{prediction_id}/gradcam", route_paths)


if __name__ == "__main__":
    unittest.main()
