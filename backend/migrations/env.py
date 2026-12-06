
from logging.config import fileConfig

from alembic import context

from backend.app.database.connection import Base, engine

# Import all models so Alembic can detect their tables
from backend.app.models.user import User
from backend.app.models.patient import Patient
from backend.app.models.retinal_image import RetinalImage
from backend.app.models.prediction import Prediction
from backend.app.models.report import Report, ReportVersion
from backend.app.models.knowledge_document import KnowledgeDocument
from backend.app.models.document_embedding import DocumentEmbedding
from backend.app.models.clinical_workflow import DoctorCarePlan, DoctorPatientAccess, DoctorReview

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# SQLAlchemy metadata for migration autogeneration
target_metadata = Base.metadata


def run_migrations_offline():
    """Run migrations without creating a database connection."""

    context.configure(
        url=str(engine.url),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """Run migrations using an active database connection."""

    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
