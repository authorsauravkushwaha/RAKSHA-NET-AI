"""telemetry provenance: observed_at + meta

Revision ID: b7c1d2e3f4a5
Revises: a5660864545e
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

revision = 'b7c1d2e3f4a5'
down_revision = 'a5660864545e'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('telemetry_events', sa.Column('observed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('telemetry_events', sa.Column('meta', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('telemetry_events', 'meta')
    op.drop_column('telemetry_events', 'observed_at')
