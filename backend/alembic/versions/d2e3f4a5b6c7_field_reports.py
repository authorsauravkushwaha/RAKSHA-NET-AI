"""Public field reports with a private review queue."""
import sqlalchemy as sa
from alembic import op

revision = "d2e3f4a5b6c7"
down_revision = "c1a2b3d4e5f6"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "field_reports", sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False), sa.Column("category", sa.String(24), nullable=False),
        sa.Column("location", sa.String(120), nullable=False), sa.Column("details", sa.Text, nullable=False),
        sa.Column("urgent", sa.Boolean, nullable=False), sa.Column("lat", sa.Float), sa.Column("lng", sa.Float),
        sa.Column("status", sa.String(16), nullable=False), sa.Column("review_note", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("expires_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_field_reports_status_created", "field_reports", ["status", "created_at"])


def downgrade():
    op.drop_index("ix_field_reports_status_created", table_name="field_reports")
    op.drop_table("field_reports")
