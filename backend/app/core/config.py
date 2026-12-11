
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):

    DATABASE_URL: str = Field(min_length=1)

    JWT_SECRET_KEY: str = Field(min_length=32)

    JWT_ALGORITHM: str = "HS256"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=30,
        gt=0,
        le=1440,
    )

    GOOGLE_API_KEY: str | None = None
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-2"
    GEMINI_REPORT_MODEL: str = "gemini-3.8-flash"
    GEMINI_EMBEDDING_DIMENSION: int = Field(default=384, ge=128, le=3072)
    GEMINI_TIMEOUT_MS: int = Field(default=30000, ge=1000, le=300000)
    GEMINI_REPORT_TIMEOUT_MS: int = Field(default=60000, ge=1000, le=300000)
    KNOWLEDGE_STORAGE_DIR: str = "backend/storage/knowledge_documents"
    KNOWLEDGE_MAX_UPLOAD_BYTES: int = Field(default=25 * 1024 * 1024, ge=1024)
    KNOWLEDGE_CHUNK_SIZE: int = Field(default=1200, ge=200, le=10000)
    KNOWLEDGE_CHUNK_OVERLAP: int = Field(default=150, ge=0, le=2000)
    KNOWLEDGE_TOP_K: int = Field(default=5, ge=1, le=50)
    KNOWLEDGE_MIN_SIMILARITY: float = Field(default=0.35, ge=-1, le=1)
    REPORT_STORAGE_DIR: str = "backend/storage/reports"
    REPORT_MAX_RETRIEVED_SOURCES: int = Field(default=5, ge=1, le=20)
    # Mona is the active trained model; EfficientNet remains selectable for existing deployments.
    DR_MODEL_PROVIDER: str = "mona_resnet50_cbam"
    MONA_CHECKPOINT_PATH: str = "../Diabetic-Retinopathy-Mona/checkpoints/best_model.pt"

    @model_validator(mode="after")
    def validate_knowledge_configuration(self):
        if self.KNOWLEDGE_CHUNK_OVERLAP >= self.KNOWLEDGE_CHUNK_SIZE:
            raise ValueError("KNOWLEDGE_CHUNK_OVERLAP must be smaller than KNOWLEDGE_CHUNK_SIZE.")
        if self.GEMINI_EMBEDDING_DIMENSION != 384:
            raise ValueError("GEMINI_EMBEDDING_DIMENSION must remain 384 until the vector schema is migrated.")
        return self

    @field_validator("DR_MODEL_PROVIDER")
    @classmethod
    def validate_dr_model_provider(cls, value: str) -> str:
        provider = value.strip().lower()
        if provider not in {"mona_resnet50_cbam", "efficientnet_b0"}:
            raise ValueError("DR_MODEL_PROVIDER must be mona_resnet50_cbam or efficientnet_b0.")
        return provider

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url_is_present(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("DATABASE_URL must not be empty.")
        return normalized

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
