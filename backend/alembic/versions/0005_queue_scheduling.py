"""add tokens, queue scheduling, and unloading records"""
from alembic import op
import sqlalchemy as sa

revision = "0005_queue_schedule"
down_revision = "0004_ml_results"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "queue_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_number", sa.String(32), nullable=False, unique=True),
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey("crop_submissions.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("queue_position", sa.Integer()),
        sa.Column("status", sa.String(20), nullable=False, server_default="waiting"),
        sa.Column("predicted_duration", sa.Numeric(10, 2), nullable=False),
        sa.Column("estimated_waiting_time", sa.Numeric(10, 2)),
        sa.Column("assigned_bay_id", sa.Integer(), sa.ForeignKey("unloading_bays.id", ondelete="SET NULL")),
        sa.Column("scheduled_start", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('waiting', 'called', 'unloading', 'completed', 'cancelled')", name="ck_queue_tokens_status"),
        sa.CheckConstraint("predicted_duration > 0", name="ck_queue_tokens_duration_positive"),
    )
    for column in ("token_number", "submission_id", "queue_position", "status", "assigned_bay_id", "created_at"):
        op.create_index(f"ix_queue_tokens_{column}", "queue_tokens", [column])
    op.create_table(
        "unloading_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_id", sa.Integer(), sa.ForeignKey("queue_tokens.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("actual_start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actual_end_time", sa.DateTime(timezone=True)),
        sa.Column("actual_duration", sa.Numeric(10, 2)),
        sa.Column("operator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.create_index("ix_unloading_records_token_id", "unloading_records", ["token_id"])

def downgrade():
    op.drop_index("ix_unloading_records_token_id", table_name="unloading_records")
    op.drop_table("unloading_records")
    for column in ("created_at", "assigned_bay_id", "status", "queue_position", "submission_id", "token_number"):
        op.drop_index(f"ix_queue_tokens_{column}", table_name="queue_tokens")
    op.drop_table("queue_tokens")
