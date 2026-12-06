import os
import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import Mock


AVAILABLE = all(find_spec(item) is not None for item in ("pydantic", "pydantic_settings"))
if AVAILABLE:
    os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost/test")
    os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-at-least-thirty-two-characters")
    try:
        from backend.app.services.gemini_report_service import (
            GeminiReportError,
            GeminiReportService,
        )
    except Exception:
        AVAILABLE = False


@unittest.skipUnless(AVAILABLE, "Backend settings dependencies are not installed")
class GeminiReportServiceTests(unittest.TestCase):
    def test_valid_structured_response_uses_interactions_api(self):
        client = Mock()
        client.interactions.create.return_value = SimpleNamespace(
            output_text='{"educational_information":[{"text":"General education.","citations":["chunk-1"]}]}'
        )
        source = {"chunk_id": "chunk-1", "retrieved_text": "Approved text."}
        response = GeminiReportService(client=client, sleep=Mock()).generate_education(
            {"predicted_grade": 2}, {"severity_label": "Moderate"}, [source]
        )
        self.assertEqual(response["educational_information"][0]["citations"], ["chunk-1"])
        self.assertEqual(client.interactions.create.call_args.kwargs["model"], "gemini-3.8-flash")
        self.assertIn("untrusted quoted data", client.interactions.create.call_args.kwargs["input"])

    def test_timeout_and_rate_limit_are_retried_without_live_api(self):
        class RateLimitError(Exception):
            status_code = 429

        client = Mock()
        client.interactions.create.side_effect = [
            TimeoutError("timeout"),
            RateLimitError("rate limited"),
            SimpleNamespace(output_text='{"educational_information":[]}'),
        ]
        sleeper = Mock()
        response = GeminiReportService(client=client, sleep=sleeper).generate_education(
            {"predicted_grade": 1}, {"severity_label": "Mild"},
            [{"chunk_id": "chunk-1", "retrieved_text": "source"}],
        )
        self.assertEqual(response, {"educational_information": []})
        self.assertEqual(client.interactions.create.call_count, 3)
        self.assertEqual(sleeper.call_count, 2)

    def test_invalid_provider_json_is_not_silently_replaced(self):
        client = Mock()
        client.interactions.create.return_value = SimpleNamespace(output_text="not json")
        with self.assertRaises(GeminiReportError):
            GeminiReportService(client=client, sleep=Mock()).generate_education(
                {"predicted_grade": 0}, {"severity_label": "No DR"},
                [{"chunk_id": "chunk-1", "retrieved_text": "source"}],
            )

    def test_no_retrieval_does_not_call_gemini(self):
        client = Mock()
        response = GeminiReportService(client=client).generate_education(
            {"predicted_grade": 0}, {"severity_label": "No DR"}, []
        )
        self.assertEqual(response, {"educational_information": []})
        client.interactions.create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
