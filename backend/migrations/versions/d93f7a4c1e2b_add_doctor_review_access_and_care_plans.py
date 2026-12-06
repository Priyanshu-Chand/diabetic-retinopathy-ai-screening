"""Add doctor access grants, immutable review history, and care plans.

Revision ID: d93f7a4c1e2b
Revises: c7910ef14a22
"""

from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision: str = "d93f7a4c1e2b"
down_revision: Union[str, Sequence[str], None] = "c7910ef14a22"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "doctor_patient_access",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("doctor_user_id", sa.UUID(), nullable=False),
        sa.Column("patient_id", sa.UUID(), nullable=False),
        sa.Column("granted_by_admin_user_id", sa.UUID(), nullable=False),
        sa.Column("grant_reason", sa.String(length=500), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("revoked_by_admin_user_id", sa.UUID(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["doctor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["granted_by_admin_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["revoked_by_admin_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_doctor_patient_access_doctor_user_id", "doctor_patient_access", ["doctor_user_id"])
    op.create_index("ix_doctor_patient_access_patient_id", "doctor_patient_access", ["patient_id"])
    op.create_index(
        "uq_doctor_patient_access_active", "doctor_patient_access",
        ["doctor_user_id", "patient_id"], unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "doctor_reviews",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("prediction_id", sa.UUID(), nullable=False),
        sa.Column("doctor_user_id", sa.UUID(), nullable=False),
        sa.Column("review_status", sa.String(length=20), nullable=False),
        sa.Column("doctor_assessed_grade", sa.SmallInteger(), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=False),
        sa.Column("patient_visible_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("review_status IN ('IN_REVIEW', 'REVIEWED')", name="ck_doctor_reviews_status"),
        sa.CheckConstraint(
            "doctor_assessed_grade IS NULL OR doctor_assessed_grade BETWEEN 0 AND 4",
            name="ck_doctor_reviews_grade",
        ),
        sa.ForeignKeyConstraint(["prediction_id"], ["predictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["doctor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_doctor_reviews_prediction_id", "doctor_reviews", ["prediction_id"])
    op.create_index("ix_doctor_reviews_doctor_user_id", "doctor_reviews", ["doctor_user_id"])
    op.create_index("ix_doctor_reviews_prediction_created", "doctor_reviews", ["prediction_id", "created_at"])

    # Preserve any legacy latest-review record that predates the audit table.
    bind = op.get_bind()
    legacy_reviews = bind.execute(sa.text(
        "SELECT id, reviewed_by_user_id, review_status, reviewed_grade, review_notes, "
        "COALESCE(reviewed_at, created_at) AS reviewed_at FROM predictions "
        "WHERE reviewed_by_user_id IS NOT NULL AND review_status IN ('IN_REVIEW', 'REVIEWED')"
    )).mappings()
    doctor_reviews = sa.table(
        "doctor_reviews",
        sa.column("id", sa.UUID()),
        sa.column("prediction_id", sa.UUID()),
        sa.column("doctor_user_id", sa.UUID()),
        sa.column("review_status", sa.String()),
        sa.column("doctor_assessed_grade", sa.SmallInteger()),
        sa.column("review_notes", sa.Text()),
        sa.column("patient_visible_summary", sa.Text()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    for item in legacy_reviews:
        bind.execute(doctor_reviews.insert().values(
            id=uuid4(),
            prediction_id=item["id"],
            doctor_user_id=item["reviewed_by_user_id"],
            review_status=item["review_status"],
            doctor_assessed_grade=item["reviewed_grade"],
            review_notes=item["review_notes"] or "",
            patient_visible_summary=None,
            created_at=item["reviewed_at"],
        ))

    op.create_table(
        "doctor_care_plans",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("patient_id", sa.UUID(), nullable=False),
        sa.Column("prediction_id", sa.UUID(), nullable=False),
        sa.Column("doctor_user_id", sa.UUID(), nullable=False),
        sa.Column("assessment_summary", sa.Text(), nullable=False),
        sa.Column("follow_up_recommendation", sa.Text(), nullable=False),
        sa.Column("general_care_instructions", sa.Text(), nullable=False),
        sa.Column("follow_up_date", sa.Date(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(assessment_summary) > 0", name="ck_care_plan_assessment_nonempty"),
        sa.CheckConstraint("length(follow_up_recommendation) > 0", name="ck_care_plan_followup_nonempty"),
        sa.CheckConstraint("length(general_care_instructions) > 0", name="ck_care_plan_instructions_nonempty"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prediction_id"], ["predictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["doctor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_doctor_care_plans_patient_id", "doctor_care_plans", ["patient_id"])
    op.create_index("ix_doctor_care_plans_prediction_id", "doctor_care_plans", ["prediction_id"])
    op.create_index("ix_doctor_care_plans_doctor_user_id", "doctor_care_plans", ["doctor_user_id"])
    op.create_index("ix_doctor_care_plans_patient_approved", "doctor_care_plans", ["patient_id", "approved_at"])


def downgrade() -> None:
    op.drop_index("ix_doctor_care_plans_patient_approved", table_name="doctor_care_plans")
    op.drop_index("ix_doctor_care_plans_doctor_user_id", table_name="doctor_care_plans")
    op.drop_index("ix_doctor_care_plans_prediction_id", table_name="doctor_care_plans")
    op.drop_index("ix_doctor_care_plans_patient_id", table_name="doctor_care_plans")
    op.drop_table("doctor_care_plans")
    op.drop_index("ix_doctor_reviews_prediction_created", table_name="doctor_reviews")
    op.drop_index("ix_doctor_reviews_doctor_user_id", table_name="doctor_reviews")
    op.drop_index("ix_doctor_reviews_prediction_id", table_name="doctor_reviews")
    op.drop_table("doctor_reviews")
    op.drop_index("uq_doctor_patient_access_active", table_name="doctor_patient_access")
    op.drop_index("ix_doctor_patient_access_patient_id", table_name="doctor_patient_access")
    op.drop_index("ix_doctor_patient_access_doctor_user_id", table_name="doctor_patient_access")
    op.drop_table("doctor_patient_access")
