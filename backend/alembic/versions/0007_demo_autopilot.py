"""Lets operators pause the simulated traffic used in demos.

Revision ID: 0007_demo_autopilot
Revises: 0006_fair_queue
"""
import sqlalchemy as sa
from alembic import op

revision = "0007_demo_autopilot"
down_revision = "0006_fair_queue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mandi_settings", sa.Column("autopilot", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    op.drop_column("mandi_settings", "autopilot")
