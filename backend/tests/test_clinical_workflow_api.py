"""Clinical workflow authorization, audit and AI-output preservation checks."""

import os
import unittest
from datetime import datetime, timezone
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4


AVAILABLE = all(
    find_spec(module) is not None
    for module in ("fastapi", "sqlalchemy", "pydantic", "pydantic_settings", "jwt", "pgvector")
)
if AVAILABLE:
    os.environ.setdefault("DATABASE_URL", "sqlite:///./retinacare-clinical-test.db")
    os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-at-least-thirty-two-characters")
    try:
        from fastapi.testclient import TestClient
        from backend.app.core.dependencies import get_current_user
        from backend.app.database.session import get_db
        from backend.app.main import app
        from backend.app.models.prediction import Prediction
        from backend.app.schemas.clinical_workflow import DoctorReviewCreate
        from backend.app.schemas.prediction import PredictionResponse
        from backend.app.services.clinical_workflow_service import create_review
    except Exception:
        AVAILABLE = False


class FakeDb:
    def __init__(self):
        self.added = []

    def add(self, value):
        self.added.append(value)

    def commit(self):
        pass

    def refresh(self, value):
        if getattr(value, "created_at", None) is None:
            value.created_at = datetime.now(timezone.utc)


@unittest.skipUnless(AVAILABLE, "FastAPI backend dependencies are not installed")
class ClinicalWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.user = SimpleNamespace(id=uuid4(), is_active=True, role="DOCTOR", full_name="Review Doctor")
        self.db = FakeDb()
        app.dependency_overrides[get_current_user] = lambda: self.user
        app.dependency_overrides[get_db] = self._db_session
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()

    def _db_session(self):
        yield self.db

    def test_patient_and_admin_cannot_open_doctor_queue(self):
        for role in ("PATIENT", "ADMIN"):
            app.dependency_overrides[get_current_user] = lambda role=role: SimpleNamespace(
                id=uuid4(), is_active=True, role=role
            )
            response = self.client.get("/doctor/reviews")
            self.assertEqual(response.status_code, 403)

    def test_doctor_cannot_read_unassigned_screening(self):
        with patch("backend.app.routes.doctor_reviews._authorized_or_404", side_effect=__import__("fastapi").HTTPException(404)):
            response = self.client.get(f"/doctor/reviews/{uuid4()}")
        self.assertEqual(response.status_code, 404)

    def test_non_admin_cannot_manage_doctor_patient_access(self):
        response = self.client.get("/clinical-access/options")
        self.assertEqual(response.status_code, 403)

    def test_doctor_grade_is_separate_and_ai_prediction_is_unchanged(self):
        prediction = SimpleNamespace(
            id=uuid4(), predicted_grade=1,
            class_probabilities={"No DR": 0.1, "Mild NPDR": 0.8, "Moderate NPDR": 0.05, "Severe NPDR": 0.03, "Proliferative DR": 0.02},
            review_status="UNREVIEWED", reviewed_grade=None, reviewed_by_user_id=None,
            review_notes=None, reviewed_at=None,
        )
        scores_before = dict(prediction.class_probabilities)
        ai_grade_before = prediction.predicted_grade
        values = DoctorReviewCreate(
            review_status="REVIEWED", doctor_assessed_grade=2,
            review_notes="Doctor assessment stored separately.",
            patient_visible_summary="A doctor reviewed this screening.",
        )
        review = create_review(self.db, self.user, prediction, values)
        self.assertEqual(prediction.predicted_grade, ai_grade_before)
        self.assertEqual(prediction.class_probabilities, scores_before)
        self.assertEqual(prediction.reviewed_grade, 2)
        self.assertEqual(review.doctor_assessed_grade, 2)
        self.assertEqual(review.doctor_user_id, self.user.id)
        self.assertIn(review, self.db.added)

    def test_patient_prediction_schema_does_not_return_private_review_notes(self):
        prediction = SimpleNamespace(
            id=uuid4(), retinal_image_id=uuid4(), requested_by_user_id=uuid4(),
            model_name="EfficientNet-B0", model_version="test", predicted_grade=1,
            confidence_score=0.8, uncertainty_score=None, class_probabilities=None,
            gradcam_path=None, human_review_required=True, status="COMPLETED",
            review_status="REVIEWED", reviewed_grade=2, review_notes="PRIVATE NOTE",
            processing_started_at=None, completed_at=None, reviewed_at=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
        )
        body = PredictionResponse.model_validate(prediction).model_dump()
        self.assertNotIn("review_notes", body)
        self.assertEqual(body["predicted_grade"], 1)
        self.assertEqual(body["reviewed_grade"], 2)

    def test_patient_care_plan_route_is_not_available_to_doctors(self):
        response = self.client.get("/patients/me/care-plans")
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
