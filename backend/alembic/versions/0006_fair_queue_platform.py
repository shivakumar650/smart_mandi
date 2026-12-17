"""Fair queue platform: booking, audit trail, notifications, rates, settings and stored images.

Revision ID: 0006_fair_queue
Revises: 0005_queue_schedule
"""
import secrets

import sqlalchemy as sa
from alembic import op

revision = "0006_fair_queue"
down_revision = "0005_queue_schedule"
branch_labels = None
depends_on = None

STATUS_CHECK = "status IN ('booked', 'waiting', 'called', 'unloading', 'completed', 'cancelled', 'no_show')"


def upgrade() -> None:
    op.alter_column("crop_submissions", "image_path", existing_type=sa.String(80), nullable=True)
    op.add_column("crop_submissions", sa.Column("crop_check", sa.String(16), nullable=False, server_default="unverified"))
    op.add_column("crop_submissions", sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_crop_submissions_is_demo", "crop_submissions", ["is_demo"])

    op.add_column("crop_quality_results", sa.Column("identified_crop", sa.String(80)))
    op.add_column("crop_quality_results", sa.Column("identified_confidence", sa.Numeric(6, 5)))
    op.add_column("crop_quality_results", sa.Column("crop_candidates", sa.JSON()))
    op.add_column("crop_quality_results", sa.Column("operator_grade", sa.String(16)))
    op.add_column("crop_quality_results", sa.Column("graded_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")))

    op.drop_constraint("ck_queue_tokens_status", "queue_tokens", type_="check")
    op.create_check_constraint("ck_queue_tokens_status", "queue_tokens", STATUS_CHECK)
    op.add_column("queue_tokens", sa.Column("public_code", sa.String(12)))
    op.add_column("queue_tokens", sa.Column("booked_for", sa.DateTime(timezone=True)))
    op.add_column("queue_tokens", sa.Column("checked_in_at", sa.DateTime(timezone=True)))
    op.add_column("queue_tokens", sa.Column("called_at", sa.DateTime(timezone=True)))
    op.add_column("queue_tokens", sa.Column("priority_score", sa.Numeric(10, 2)))
    op.add_column("queue_tokens", sa.Column("priority_breakdown", sa.JSON()))
    op.add_column("queue_tokens", sa.Column("boost_minutes", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("queue_tokens", sa.Column("boost_reason", sa.String(160)))
    op.add_column("queue_tokens", sa.Column("no_show_count", sa.Integer(), nullable=False, server_default="0"))

    connection = op.get_bind()
    for (token_id,) in connection.execute(sa.text("SELECT id FROM queue_tokens")).fetchall():
        connection.execute(sa.text("UPDATE queue_tokens SET public_code = :code, checked_in_at = created_at WHERE id = :id"),
                           {"code": secrets.token_hex(3).upper(), "id": token_id})
    op.alter_column("queue_tokens", "public_code", existing_type=sa.String(12), nullable=False)
    op.create_index("ix_queue_tokens_public_code", "queue_tokens", ["public_code"], unique=True)

    op.create_table(
        "submission_images",
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey("crop_submissions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("content_type", sa.String(32), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
    )
    op.create_table(
        "queue_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_id", sa.Integer(), sa.ForeignKey("queue_tokens.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("detail", sa.JSON()),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_queue_events_token_id", "queue_events", ["token_id"])
    op.create_index("ix_queue_events_kind", "queue_events", ["kind"])
    op.create_index("ix_queue_events_created_at", "queue_events", ["created_at"])
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("farmer_id", sa.Integer(), sa.ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_id", sa.Integer(), sa.ForeignKey("queue_tokens.id", ondelete="CASCADE")),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("params", sa.JSON()),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_notifications_farmer_id", "notifications", ["farmer_id"])
    op.create_index("ix_notifications_token_id", "notifications", ["token_id"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])
    op.create_table(
        "daily_rates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rate_date", sa.Date(), nullable=False),
        sa.Column("crop_key", sa.String(80), nullable=False),
        sa.Column("min_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("modal_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("max_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.UniqueConstraint("rate_date", "crop_key", name="uq_daily_rates_date_crop"),
        sa.CheckConstraint("min_price > 0 AND modal_price >= min_price AND max_price >= modal_price", name="ck_daily_rates_order"),
    )
    op.create_index("ix_daily_rates_rate_date", "daily_rates", ["rate_date"])
    op.create_table(
        "mandi_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("mandi_name", sa.String(120), nullable=False, server_default="Smart Mandi"),
        sa.Column("queue_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_tick_at", sa.DateTime(timezone=True)),
        sa.Column("weights", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("grace_minutes", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("slot_capacity_per_hour", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("open_hour", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("close_hour", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("auto_dispatch", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    for table in ("mandi_settings", "daily_rates", "notifications", "queue_events", "submission_images"):
        op.drop_table(table)
    op.drop_index("ix_queue_tokens_public_code", table_name="queue_tokens")
    for column in ("no_show_count", "boost_reason", "boost_minutes", "priority_breakdown", "priority_score", "called_at", "checked_in_at", "booked_for", "public_code"):
        op.drop_column("queue_tokens", column)
    op.drop_constraint("ck_queue_tokens_status", "queue_tokens", type_="check")
    op.create_check_constraint("ck_queue_tokens_status", "queue_tokens", "status IN ('waiting', 'called', 'unloading', 'completed', 'cancelled')")
    for column in ("graded_by", "operator_grade", "crop_candidates", "identified_confidence", "identified_crop"):
        op.drop_column("crop_quality_results", column)
    op.drop_index("ix_crop_submissions_is_demo", table_name="crop_submissions")
    op.drop_column("crop_submissions", "is_demo")
    op.drop_column("crop_submissions", "crop_check")
