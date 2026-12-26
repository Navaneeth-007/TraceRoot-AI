"""Partition public runs without changing the local incident contract."""

import sqlalchemy as sa
from alembic import op

revision = "0003_demo_sessions"
down_revision = "0002_events"


def upgrade():
    op.add_column("incidents", sa.Column("scope", sa.String(64), nullable=True))
    op.create_index("ix_incidents_scope", "incidents", ["scope"])


def downgrade():
    op.drop_index("ix_incidents_scope", table_name="incidents")
    op.drop_column("incidents", "scope")
