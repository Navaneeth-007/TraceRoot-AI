"""Persist incidents and their observed evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0001_incidents"
down_revision = None


def upgrade():
    op.create_table(
        "incidents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("service", sa.String(64), nullable=False),
    )
    op.create_table(
        "investigations",
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id"), primary_key=True),
        sa.Column("finding", sa.String(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("investigations")
    op.drop_table("incidents")
