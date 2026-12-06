import os
import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4


AVAILABLE = all(
    find_spec(item) is not None
    for item in ("sqlalchemy", "pydantic_settings", "pgvector")
)
if AVAILABLE:
    os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost/test")
    os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-at-least-thirty-two-characters")
    try:
        from backend.app.services.report_generation_service import (
            generate_or_get_patient_report,
        )
        from backend.app.models.report import Report, ReportVersion
    except Exception:
        AVAILABLE = False


SCORES = {
    "No DR": 0.05,
    "Mild NPDR": 0.1,
    "Moderate NPDR": 0.7,
    "Severe NPDR": 0.1,
    "Proliferative DR": 0.05,
}


class FakeResult:
    def __init__(self, row=None):
        self.row = row

    def first(self):
        return self.row


class FakeDb:
    def __init__(self, scalar_values, prediction_row):
        self.scalar_values = list(scalar_values)
        self.prediction_row = prediction_row
        self.execute_calls = 0
        self.added = []
        self.commits = 0

    def scalar(self, statement):
        return self.scalar_values.pop(0)

    def execute(self, statement, params=None):
        self.execute_calls += 1
        return FakeResult(self.prediction_row if self.execute_calls == 1 else None)

    def add(self, item):
        self.added.append(item)

    def commit(self):
        self.commits += 1

    def refresh(self, item):
        pass

    def rollback(self):
        pass


@unittest.skipUnless(AVAILABLE, "Backend database dependencies are not installed")
class ReportGenerationServiceTests(unittest.TestCase):
    def setUp(self):
        self.user_id = uuid4()
        self.patient = SimpleNamespace(id=uuid4(), user_id=self.user_id, patient_code="RC-TEST")
        self.prediction = SimpleNamespace(
            id=uuid4(), retinal_image_id=uuid4(), requested_by_user_id=self.user_id,
            status="COMPLETED", predicted_grade=2, class_probabilities=dict(SCORES),
            review_status="UNREVIEWED", model_name="EfficientNet-B0", model_version="V2", uncertainty_score=None,
        )
        self.image = SimpleNamespace(id=self.prediction.retinal_image_id, eye_side="LEFT")
        self.row = (self.prediction, self.image)

    def test_report_stays_linked_to_exact_patient_and_prediction(self):
        db = FakeDb([self.patient, None, 0], self.row)
        report, version = generate_or_get_patient_report(
            db, user_id=self.user_id, prediction_id=self.prediction.id
        )
        self.assertIsInstance(report, Report)
        self.assertIsInstance(version, ReportVersion)
        self.assertEqual(report.patient_id, self.patient.id)
        self.assertEqual(report.prediction_id, self.prediction.id)
        self.assertEqual(version.report_id, report.id)
        self.assertEqual(version.structured_findings["ai_screening_result"]["class_scores"], SCORES)
        self.assertEqual(version.structured_findings["eye_side"], "LEFT")

    def test_patient_cannot_generate_report_for_prediction_not_owned(self):
        db = FakeDb([self.patient], None)
        with self.assertRaisesRegex(LookupError, "Prediction not found"):
            generate_or_get_patient_report(db, user_id=self.user_id, prediction_id=uuid4())
        self.assertEqual(db.added, [])

    def test_repeat_request_returns_existing_version_without_gemini_or_duplicate(self):
        report = SimpleNamespace(id=uuid4(), versions=[])
        version = SimpleNamespace(id=uuid4(), report_id=report.id, version_number=1)
        db = FakeDb([self.patient, report, version], self.row)
        with patch("backend.app.services.report_generation_service.gemini_report_service.generate_education") as generate:
            result_report, result_version = generate_or_get_patient_report(
                db, user_id=self.user_id, prediction_id=self.prediction.id
            )
        self.assertIs(result_report, report)
        self.assertIs(result_version, version)
        self.assertEqual(db.added, [])
        self.assertEqual(db.commits, 0)
        generate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
