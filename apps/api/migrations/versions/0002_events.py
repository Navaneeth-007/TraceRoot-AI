"""Append proof and review records without editing the incident."""

import sqlalchemy as sa
from alembic import op

revision = "0002_events"
down_revision = "0001_incidents"


def upgrade():
    op.create_table(
        "events",
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id"), primary_key=True),
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("at", sa.String(40), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False),
    )


def downgrade():
    op.drop_table("events")
