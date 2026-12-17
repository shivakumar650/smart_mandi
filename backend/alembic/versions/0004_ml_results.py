"""persist ML outputs and their provenance"""
from alembic import op
import sqlalchemy as sa

revision = "0004_ml_results"
down_revision = "0003_unloading_bays"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "crop_quality_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey("crop_submissions.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("predicted_quality", sa.String(16), nullable=False),
        sa.Column("confidence", sa.Numeric(6, 5), nullable=True),
        sa.Column("class_probabilities", sa.JSON(), nullable=True),
        sa.Column("model_version", sa.String(120), nullable=False),
        sa.Column("inference_source", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_crop_quality_results_submission_id", "crop_quality_results", ["submission_id"])
    op.create_table(
        "prediction_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey("crop_submissions.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("predicted_duration", sa.Numeric(10, 2), nullable=False),
        sa.Column("actual_duration", sa.Numeric(10, 2), nullable=True),
        sa.Column("model_version", sa.String(120), nullable=False),
        sa.Column("training_data_source", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_prediction_records_submission_id", "prediction_records", ["submission_id"])

def downgrade():
    op.drop_index("ix_prediction_records_submission_id", table_name="prediction_records")
    op.drop_table("prediction_records")
    op.drop_index("ix_crop_quality_results_submission_id", table_name="crop_quality_results")
    op.drop_table("crop_quality_results")
