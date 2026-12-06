import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4


AVAILABLE = all(
    find_spec(item) is not None for item in ("reportlab", "pydantic_settings", "sqlalchemy", "pgvector")
)
if AVAILABLE:
    os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost/test")
    os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-at-least-thirty-two-characters")
    try:
        from backend.app.services.report_pdf_service import create_report_pdf, resolve_report_pdf
    except Exception:
        AVAILABLE = False


@unittest.skipUnless(AVAILABLE, "ReportLab or backend dependencies are not installed")
class ReportPdfServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.report = SimpleNamespace(id=uuid4(), prediction_id=uuid4())
        self.version = SimpleNamespace(
            version_number=1,
            pdf_storage_path=None,
            cited_sources=[],
            structured_findings={
                "report_id": str(self.report.id), "report_created_at": "2026-01-01T00:00:00Z",
                "patient_reference": "RC-TEST", "prediction_id": str(self.report.prediction_id),
                "retinal_image_id": str(uuid4()), "eye_side": "LEFT",
                "model_name": "EfficientNet-B0", "model_version": "V2",
                "ai_screening_result": {"predicted_grade": 0, "severity_label": "No DR detected by model",
                                         "class_scores": {"No DR": 1.0}},
                "patient_friendly_interpretation": {"explanation": "Research result.",
                    "screening_summary": "Does not prove a completely healthy eye.",
                    "what_result_may_mean": "Research result.", "recommended_next_step": "See an eye specialist.",
                    "doctor_review_required": True, "review_priority": "ROUTINE"},
                "educational_information": [], "disclaimers": ["Research-only."],
            },
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_pdf_created_and_resolved_only_from_expected_private_path(self):
        with patch("backend.app.services.report_pdf_service.report_storage_directory", return_value=Path(self.temp_dir.name)):
            path = create_report_pdf(self.report, self.version)
            self.version.pdf_storage_path = str(path)
            self.assertEqual(path.read_bytes()[:5], b"%PDF-")
            self.assertEqual(resolve_report_pdf(self.version, self.report), path.resolve())
            self.version.pdf_storage_path = str(Path(self.temp_dir.name).parent / "other.pdf")
            with self.assertRaises(ValueError):
                resolve_report_pdf(self.version, self.report)


if __name__ == "__main__":
    unittest.main()
