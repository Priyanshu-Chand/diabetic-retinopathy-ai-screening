"""Add safe document review and versioned ingestion metadata."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a842d09e6b31"
down_revision: Union[str, Sequence[str], None] = "f1f065b03553"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing databases already have document_embeddings; this is idempotent.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column("knowledge_documents", sa.Column("source_name", sa.String(255), nullable=True))
    op.add_column("knowledge_documents", sa.Column("uploaded_by_user_id", sa.UUID(), nullable=True))
    op.add_column(
        "knowledge_documents",
        sa.Column("verification_status", sa.String(20), server_default="UNVERIFIED", nullable=False),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("current_ingestion_version", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_foreign_key(
        "fk_knowledge_documents_uploaded_by_user_id_users",
        "knowledge_documents", "users", ["uploaded_by_user_id"], ["id"], ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_knowledge_documents_verification_status", "knowledge_documents",
        "verification_status IN ('UNVERIFIED', 'APPROVED', 'REJECTED')",
    )
    op.execute("UPDATE knowledge_documents SET source_name = publisher WHERE source_name IS NULL")
    op.drop_constraint("uq_document_embeddings_document_chunk", "document_embeddings", type_="unique")
    op.add_column(
        "document_embeddings", sa.Column("ingestion_version", sa.Integer(), server_default="1", nullable=False)
    )
    op.create_unique_constraint(
        "uq_document_embeddings_document_version_chunk", "document_embeddings",
        ["knowledge_document_id", "ingestion_version", "chunk_index"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_document_embeddings_document_version_chunk", "document_embeddings", type_="unique")
    op.drop_column("document_embeddings", "ingestion_version")
    op.create_unique_constraint(
        "uq_document_embeddings_document_chunk", "document_embeddings",
        ["knowledge_document_id", "chunk_index"],
    )
    op.drop_constraint("ck_knowledge_documents_verification_status", "knowledge_documents", type_="check")
    op.drop_constraint(
        "fk_knowledge_documents_uploaded_by_user_id_users", "knowledge_documents", type_="foreignkey"
    )
    for name in ("current_ingestion_version", "is_active", "verification_status", "uploaded_by_user_id", "source_name"):
        op.drop_column("knowledge_documents", name)
