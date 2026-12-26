"""Render the proposed service migration offline. Never apply it to the live demo."""

from alembic import context

if not context.is_offline_mode():
    raise RuntimeError("Use --sql and review the generated DDL in an isolated database.")
context.configure(url="postgresql://", version_table="orders_revision", literal_binds=True)
with context.begin_transaction():
    context.run_migrations()
