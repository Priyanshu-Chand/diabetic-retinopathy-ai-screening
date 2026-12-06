import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost/test")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-long-enough")

try:
    from backend.app.services.knowledge_embeddings import (
        EmbeddingServiceError,
        GeminiEmbeddingService,
    )
except (ImportError, RuntimeError):  # Backend dependencies may not be installed in a fresh checkout.
    GeminiEmbeddingService = None


@unittest.skipIf(GeminiEmbeddingService is None, "Backend dependencies are not installed")
class KnowledgeEmbeddingTests(unittest.TestCase):
    def test_retries_transient_errors_and_validates_vector(self):
        client = Mock()
        transient = TimeoutError("transient")
        client.models.embed_content.side_effect = [
            transient,
            SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * 384)]),
        ]
        sleeper = Mock()
        service = GeminiEmbeddingService(client=client, sleep=sleeper)
        vector = service.embed_query("DR screening")
        self.assertEqual(len(vector), 384)
        self.assertEqual(client.models.embed_content.call_count, 2)
        sleeper.assert_called_once()

    def test_rejects_invalid_vector_size(self):
        client = Mock()
        client.models.embed_content.return_value = SimpleNamespace(
            embeddings=[SimpleNamespace(values=[0.1] * 20)]
        )
        with self.assertRaises(EmbeddingServiceError):
            GeminiEmbeddingService(client=client, sleep=Mock()).embed_query("query")


if __name__ == "__main__":
    unittest.main()
