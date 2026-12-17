"""Add farmer vehicles and crop submissions.

Revision ID: 0002_vehicles_submissions
Revises: 0001_users_and_farmers
Create Date: 2026-11-04
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_vehicles_submissions"
down_revision = "0001_users_and_farmers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vehicles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("farmer_id", sa.Integer(), nullable=False),
        sa.Column("registration_number", sa.String(length=20), nullable=False),
        sa.Column("vehicle_type", sa.String(length=20), nullable=False),
        sa.Column("capacity", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("vehicle_type IN ('Tractor', 'Truck', 'Mini Truck', 'Other')", name="ck_vehicles_type"),
        sa.CheckConstraint("capacity > 0", name="ck_vehicles_capacity_positive"),
        sa.ForeignKeyConstraint(["farmer_id"], ["farmers.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("registration_number", name="uq_vehicles_registration_number"),
    )
    op.create_index("ix_vehicles_farmer_id", "vehicles", ["farmer_id"])

    op.create_table(
        "crop_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("farmer_id", sa.Integer(), nullable=False),
        sa.Column("vehicle_id", sa.Integer(), nullable=False),
        sa.Column("crop_type", sa.String(length=80), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("image_path", sa.String(length=80), nullable=False),
        sa.Column("moisture_reading", sa.Numeric(5, 2), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="analysis_pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_crop_submissions_quantity_positive"),
        sa.CheckConstraint("moisture_reading IS NULL OR (moisture_reading >= 0 AND moisture_reading <= 100)", name="ck_crop_submissions_moisture_range"),
        sa.ForeignKeyConstraint(["farmer_id"], ["farmers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_crop_submissions_farmer_id", "crop_submissions", ["farmer_id"])
    op.create_index("ix_crop_submissions_vehicle_id", "crop_submissions", ["vehicle_id"])
    op.create_index("ix_crop_submissions_status", "crop_submissions", ["status"])


def downgrade() -> None:
    op.drop_index("ix_crop_submissions_status", table_name="crop_submissions")
    op.drop_index("ix_crop_submissions_vehicle_id", table_name="crop_submissions")
    op.drop_index("ix_crop_submissions_farmer_id", table_name="crop_submissions")
    op.drop_table("crop_submissions")
    op.drop_index("ix_vehicles_farmer_id", table_name="vehicles")
    op.drop_table("vehicles")

