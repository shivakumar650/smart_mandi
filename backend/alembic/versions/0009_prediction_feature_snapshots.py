"""Store prediction-time features for valid regression training exports."""
import sqlalchemy as sa
from alembic import op

revision = "0009_prediction_features"
down_revision = "0008_whatsapp_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("prediction_records", sa.Column("feature_snapshot", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("prediction_records", "feature_snapshot")
