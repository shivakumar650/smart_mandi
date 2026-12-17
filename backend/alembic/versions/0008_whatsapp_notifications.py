"""Add farmer WhatsApp consent and notification delivery outbox fields.

Revision ID: 0008_whatsapp_notifications
Revises: 0007_demo_autopilot
"""
import sqlalchemy as sa
from alembic import op

revision = "0008_whatsapp_notifications"
down_revision = "0007_demo_autopilot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("farmers", sa.Column("whatsapp_opt_in", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("farmers", sa.Column("whatsapp_opted_in_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("farmers", sa.Column("whatsapp_opted_out_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("notifications", sa.Column("whatsapp_status", sa.String(length=16), server_default="skipped", nullable=False))
    op.add_column("notifications", sa.Column("whatsapp_attempts", sa.Integer(), server_default="0", nullable=False))
    op.add_column("notifications", sa.Column("whatsapp_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("notifications", sa.Column("whatsapp_next_attempt_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("notifications", sa.Column("whatsapp_last_error", sa.String(length=1000), nullable=True))
    op.add_column("notifications", sa.Column("whatsapp_message_id", sa.String(length=128), nullable=True))
    op.create_index("ix_notifications_whatsapp_status", "notifications", ["whatsapp_status"])
    op.create_index("ix_notifications_whatsapp_next_attempt_at", "notifications", ["whatsapp_next_attempt_at"])


def downgrade() -> None:
    op.drop_index("ix_notifications_whatsapp_next_attempt_at", table_name="notifications")
    op.drop_index("ix_notifications_whatsapp_status", table_name="notifications")
    op.drop_column("notifications", "whatsapp_message_id")
    op.drop_column("notifications", "whatsapp_last_error")
    op.drop_column("notifications", "whatsapp_next_attempt_at")
    op.drop_column("notifications", "whatsapp_started_at")
    op.drop_column("notifications", "whatsapp_attempts")
    op.drop_column("notifications", "whatsapp_status")
    op.drop_column("farmers", "whatsapp_opted_out_at")
    op.drop_column("farmers", "whatsapp_opted_in_at")
    op.drop_column("farmers", "whatsapp_opt_in")
