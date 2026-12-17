"""Add unloading bay configuration.

Revision ID: 0003_unloading_bays
Revises: 0002_vehicles_submissions
Create Date: 2026-11-04
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_unloading_bays"
down_revision = "0002_vehicles_submissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "unloading_bays",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bay_name", sa.String(length=80), nullable=False),
        sa.Column("supported_crop_types", sa.JSON(), nullable=False),
        sa.Column("max_capacity", sa.Numeric(10, 2), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="available", nullable=False),
        sa.Column("current_submission_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('available', 'occupied', 'maintenance')", name="ck_unloading_bays_status"),
        sa.CheckConstraint("max_capacity > 0", name="ck_unloading_bays_capacity_positive"),
        sa.ForeignKeyConstraint(["current_submission_id"], ["crop_submissions.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("bay_name", name="uq_unloading_bays_bay_name"),
        sa.UniqueConstraint("current_submission_id", name="uq_unloading_bays_current_submission_id"),
    )
    op.create_index("ix_unloading_bays_status", "unloading_bays", ["status"])


def downgrade() -> None:
    op.drop_index("ix_unloading_bays_status", table_name="unloading_bays")
    op.drop_table("unloading_bays")

