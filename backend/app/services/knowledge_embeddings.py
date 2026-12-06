"""Gemini embeddings isolated behind a validated, retryable service."""

import math
import time
from collections.abc import Callable

from backend.app.core.config import settings


class EmbeddingServiceError(RuntimeError):
    pass


def embedding_model_version() -> str:
    return f"{settings.GEMINI_EMBEDDING_MODEL}:{settings.GEMINI_EMBEDDING_DIMENSION}"


class GeminiEmbeddingService:
    def __init__(self, client=None, sleep: Callable[[float], None] = time.sleep):
        self._client = client
        self._sleep = sleep

    @property
    def client(self):
        if self._client is None:
            if not settings.GOOGLE_API_KEY:
                raise EmbeddingServiceError("Google embedding service is not configured.")
            from google import genai

            self._client = genai.Client(
                api_key=settings.GOOGLE_API_KEY,
                http_options={"timeout": settings.GEMINI_TIMEOUT_MS},
            )
        return self._client

    def embed_document(self, title: str, text: str) -> list[float]:
        return self._embed(f"title: {title}\ntext: {text}")

    def embed_query(self, query: str) -> list[float]:
        return self._embed(f"task: search result | query: {query}")

    def _embed(self, content: str) -> list[float]:
        from backend.app.models.document_embedding import EMBEDDING_DIMENSION

        if settings.GEMINI_EMBEDDING_DIMENSION != EMBEDDING_DIMENSION:
            raise EmbeddingServiceError(
                f"Configured embedding dimension must match the database vector dimension ({EMBEDDING_DIMENSION})."
            )
        for attempt in range(3):
            try:
                response = self.client.models.embed_content(
                    model=settings.GEMINI_EMBEDDING_MODEL,
                    contents=content,
                    config={"output_dimensionality": settings.GEMINI_EMBEDDING_DIMENSION},
                )
                embeddings = getattr(response, "embeddings", None) or []
                values = getattr(embeddings[0], "values", None) if embeddings else None
                if values is None and isinstance(response, dict):
                    values = response.get("embeddings", [{}])[0].get("values")
                if values is None or len(values) != settings.GEMINI_EMBEDDING_DIMENSION:
                    raise EmbeddingServiceError("Embedding provider returned an unexpected vector dimension.")
                vector = [float(value) for value in values]
                if not all(math.isfinite(value) for value in vector) or not any(vector):
                    raise EmbeddingServiceError("Embedding provider returned invalid vector values.")
                return vector
            except EmbeddingServiceError:
                raise
            except Exception as error:
                if attempt >= 2 or not self._is_retryable(error):
                    raise EmbeddingServiceError("Embedding provider request failed.") from error
                self._sleep(0.5 * (2**attempt))
        raise EmbeddingServiceError("Embedding provider request failed.")

    @staticmethod
    def _is_retryable(error: Exception) -> bool:
        code = getattr(error, "code", None) or getattr(error, "status_code", None)
        if callable(code):
            try:
                code = code()
            except Exception:
                code = None
        if code is not None:
            try:
                return int(code) in {408, 429, 500, 502, 503, 504}
            except (TypeError, ValueError):
                pass
        name = type(error).__name__.lower()
        return any(part in name for part in ("timeout", "connection", "temporar"))


embedding_service = GeminiEmbeddingService()
