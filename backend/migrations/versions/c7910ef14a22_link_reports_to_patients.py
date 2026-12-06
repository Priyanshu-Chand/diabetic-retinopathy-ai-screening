"""Add direct patient ownership to generated reports."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c7910ef14a22"
down_revision: Union[str, Sequence[str], None] = "a842d09e6b31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("reports", sa.Column("patient_id", sa.UUID(), nullable=True))
    op.execute(
        "UPDATE reports AS r SET patient_id = p.patient_id "
        "FROM predictions AS pr "
        "JOIN retinal_images AS p ON p.id = pr.retinal_image_id "
        "WHERE r.prediction_id = pr.id"
    )
    op.alter_column("reports", "patient_id", nullable=False)
    op.create_foreign_key(
        "fk_reports_patient_id_patients", "reports", "patients",
        ["patient_id"], ["id"], ondelete="RESTRICT",
    )
    op.create_index("ix_reports_patient_id", "reports", ["patient_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_reports_patient_id", table_name="reports")
    op.drop_constraint("fk_reports_patient_id_patients", "reports", type_="foreignkey")
    op.drop_column("reports", "patient_id")
