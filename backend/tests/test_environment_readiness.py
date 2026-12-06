"""Configuration, application startup, and health response checks without services."""

import os
import unittest
from importlib.util import find_spec
from unittest.mock import MagicMock, Mock, patch


os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://test:test@127.0.0.1:5432/retinacare_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-only-secret-key-that-is-at-least-thirty-two-characters",
)


REQUIRED_MODULES = (
    "fastapi",
    "sqlalchemy",
    "pydantic",
    "pydantic_settings",
    "jwt",
    "psycopg",
    "pgvector",
    "torch",
    "torchvision",
    "cv2",
    "PIL",
)
DEPENDENCIES_AVAILABLE = all(find_spec(module) is not None for module in REQUIRED_MODULES)

if DEPENDENCIES_AVAILABLE:
    try:
        from fastapi.testclient import TestClient
        from pydantic import ValidationError

        from backend.app.core.config import Settings
        from backend.app.main import app
    except Exception:
        DEPENDENCIES_AVAILABLE = False


@unittest.skipUnless(DEPENDENCIES_AVAILABLE, "Install backend/requirements.txt to run app readiness tests")
class EnvironmentReadinessTests(unittest.TestCase):
    def test_settings_require_database_url_and_long_jwt_secret(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValidationError):
                Settings(_env_file=None, JWT_SECRET_KEY="x" * 48)

        with self.assertRaises(ValidationError):
            Settings(_env_file=None, DATABASE_URL="postgresql+psycopg://user:pass@localhost/db", JWT_SECRET_KEY="too-short")

    def test_settings_reject_blank_database_url(self):
        with self.assertRaises(ValidationError):
            Settings(_env_file=None, DATABASE_URL="   ", JWT_SECRET_KEY="test-only-secret-key-that-is-at-least-thirty-two-characters")

    def test_settings_reject_embedding_dimension_that_disagrees_with_schema(self):
        with self.assertRaises(ValidationError):
            Settings(_env_file=None, DATABASE_URL="postgresql+psycopg://user:pass@localhost/db",
                     JWT_SECRET_KEY="test-only-secret-key-that-is-at-least-thirty-two-characters",
                     GEMINI_EMBEDDING_DIMENSION=768)

    def test_app_starts_and_root_route_is_available_without_connecting_to_database(self):
        with TestClient(app) as client:
            response = client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "running")

    def test_health_reports_application_and_connected_database(self):
        connection = MagicMock()
        engine = MagicMock()
        engine.connect.return_value.__enter__.return_value = connection

        with patch("backend.app.main.engine", engine), TestClient(app) as client:
            response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "status": "healthy",
            "application": "available",
            "database": "connected",
        })
        connection.execute.assert_called_once()

    def test_health_distinguishes_database_failure_without_leaking_configuration(self):
        engine = Mock()
        engine.connect.side_effect = OSError("private database connection detail")

        with patch("backend.app.main.engine", engine), TestClient(app) as client:
            response = client.get("/health")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {
            "status": "degraded",
            "application": "available",
            "database": "unavailable",
        })
        self.assertNotIn(os.environ["DATABASE_URL"], response.text)
        self.assertNotIn(os.environ["JWT_SECRET_KEY"], response.text)
        self.assertNotIn("private database connection detail", response.text)


if __name__ == "__main__":
    unittest.main()
