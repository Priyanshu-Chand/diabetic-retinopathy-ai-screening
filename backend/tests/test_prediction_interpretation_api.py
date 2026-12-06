"""Integration checks for prediction response serialization and access guards.

The repository has no backend dependency lockfile. If the API dependencies are
not installed in the test environment, these integration checks skip cleanly.
"""

import os
import unittest
from datetime import datetime, timezone
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4


API_AVAILABLE = all(
    find_spec(module) is not None
    for module in ("fastapi", "sqlalchemy", "pydantic", "jwt")
)

if API_AVAILABLE:
    os.environ.setdefault("DATABASE_URL", "sqlite:///./retinacare-test.db")
    os.environ.setdefault(
        "JWT_SECRET_KEY",
        "test-only-secret-key-that-is-at-least-thirty-two-characters",
    )

    try:
        from fastapi.testclient import TestClient

        from backend.app.core.dependencies import get_current_user
        from backend.app.core.token import create_access_token
        from backend.app.database.session import get_db
        from backend.app.main import app
        from backend.app.routes import predictions as predictions_route
        from backend.app.services.prediction_service import create_prediction
    except Exception:
        API_AVAILABLE = False


@unittest.skipUnless(API_AVAILABLE, "FastAPI backend dependencies are not installed")
class PredictionInterpretationApiTests(unittest.TestCase):
    def setUp(self):
        self.user = SimpleNamespace(id=uuid4(), is_active=True, role="PATIENT")

        class FakeDb:
            def scalar(inner_self, statement):
                return self.user

        self.db = FakeDb()
        app.dependency_overrides[get_db] = self._db_session
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()

    def _db_session(self):
        yield self.db

    def test_prediction_endpoint_remains_authenticated(self):
        response = self.client.post(f"/predictions/{uuid4()}")
        self.assertIn(response.status_code, (401, 403))

    def test_authenticated_prediction_response_includes_derived_interpretation(self):
        image_id = uuid4()
        prediction_id = uuid4()
        scores = {
            "No DR": 0.02,
            "Mild NPDR": 0.08,
            "Moderate NPDR": 0.8,
            "Severe NPDR": 0.07,
            "Proliferative DR": 0.03,
        }
        prediction = SimpleNamespace(
            id=prediction_id,
            retinal_image_id=image_id,
            requested_by_user_id=self.user.id,
            model_name="EfficientNet-B0",
            model_version="V2",
            predicted_grade=2,
            confidence_score=0.8,
            uncertainty_score=None,
            class_probabilities=scores,
            gradcam_path=None,
            human_review_required=True,
            status="COMPLETED",
            review_status="UNREVIEWED",
            reviewed_grade=None,
            review_notes=None,
            processing_started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            reviewed_at=None,
            created_at=datetime.now(timezone.utc),
        )
        token = create_access_token(str(self.user.id), self.user.role)

        with patch.object(predictions_route, "create_prediction", return_value=prediction) as create:
            response = self.client.post(
                f"/predictions/{image_id}",
                headers={"Authorization": f"Bearer {token}"},
            )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(create.call_args.kwargs["user_id"], self.user.id)
        body = response.json()
        self.assertEqual(body["predicted_grade"], 2)
        self.assertEqual(body["class_probabilities"], scores)
        self.assertEqual(body["interpretation"]["predicted_grade"], 2)
        self.assertEqual(body["interpretation"]["class_scores"], scores)
        self.assertEqual(body["interpretation"]["prediction_id"], str(prediction_id))
        self.assertEqual(body["interpretation"]["retinal_image_id"], str(image_id))
        self.assertTrue(body["interpretation"]["human_review_required"])

    def test_prediction_service_still_rejects_missing_patient_ownership(self):
        class NoPatientDb:
            def scalar(self, statement):
                return None

        with patch("backend.app.services.prediction_service.predict_retinal_image") as infer:
            with self.assertRaisesRegex(ValueError, "Patient profile not found"):
                create_prediction(NoPatientDb(), self.user.id, uuid4())
        infer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
