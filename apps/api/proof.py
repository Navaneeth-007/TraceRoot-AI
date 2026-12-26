"""Reproduce first. Exercise only fixed, local edits in disposable controls."""

import difflib
import hashlib
import json
from pathlib import Path

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

from apps.api.diagnosis import SIGNALS, Case
from apps.api.investigator import ORDER
from fixtures.contracts import checks

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "fixtures/schema-regression"
MIGRATION = f"{SCHEMA}/migrations/versions/0001_discount.py"
ADD = "ALTER TABLE demo.orders ADD COLUMN discount_code text"
REVISION = f'''"""Add optional order discounts to the example service."""

from alembic import op

revision = "0001_discount"
down_revision = None


def upgrade():
    op.execute("{ADD}")


def downgrade():
    op.execute("ALTER TABLE demo.orders DROP COLUMN discount_code")
'''
FIXES = {"dependency": {"keyword": "pattern"}, "configuration": {"timeout_ms": 1500}}
RISKS = {
    "schema": "Adding a nullable column keeps legacy inserts valid. Schedule the DDL lock. Downgrade discards discount data.",
    "dependency": "Requires Pydantic v2. Roll back the validator and library together.",
    "configuration": "1500 ms is a demo policy. Measure downstream latency before tuning or reverting.",
}


class Unproven(Exception):
    """No safe proposal can be made."""


def digest(data) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def inputs(case: Case) -> list[str]:
    if case == "schema":
        return [
            f"{SCHEMA}/{name}"
            for name in ("001_orders.sql", "insert_order.sql", "order.json", "migrations/env.py")
        ]
    return [f"fixtures/contracts/{case}.json", "fixtures/contracts/checks.py"]


def candidate(case: Case) -> tuple[str, str, str]:
    if case == "schema":
        return MIGRATION, "", REVISION
    path = inputs(case)[0]
    return path, (ROOT / path).read_text(), json.dumps(FIXES[case]) + "\n"


def verify_schema(engine: Engine) -> tuple[str, str, str]:
    pg = engine.dialect.name == "postgresql"
    control = engine if pg else create_engine("sqlite://")
    ns = "pg_temp." if pg else ""
    source = (ROOT / SCHEMA / "001_orders.sql").read_text()
    create = (
        source.split(";")[1]
        .strip()
        .replace("CREATE TABLE IF NOT EXISTS demo.orders", "CREATE TEMP TABLE orders")
    )
    if not create.startswith("CREATE TEMP TABLE orders (") or "discount_code" in create:
        raise Unproven
    if not pg:
        create = create.replace("bigint GENERATED ALWAYS AS IDENTITY", "integer").replace(
            "now()", "CURRENT_TIMESTAMP"
        )
    insert = text(
        (ROOT / SCHEMA / "insert_order.sql").read_text().replace("demo.orders", ns + "orders")
    )
    # A connection context rolls back even on success. The target is never an UPDATE/DDL destination.
    with control.connect() as conn:
        conn.exec_driver_sql(create)
        try:
            with conn.begin_nested():
                conn.scalar(insert, ORDER)
        except DBAPIError as exc:
            if "discount_code" not in str(exc.orig) or (
                pg and getattr(exc.orig, "sqlstate", None) != "42703"
            ):
                raise Unproven from exc
        else:
            raise Unproven
        edit = candidate("schema")
        if edit[2] != REVISION:
            raise Unproven
        conn.exec_driver_sql(ADD.replace("demo.", ns))
        order_id = conn.scalar(insert, ORDER)
        stored = conn.scalar(
            text(f"SELECT discount_code FROM {ns}orders WHERE id=:id"), {"id": order_id}
        )
        if stored != ORDER["discount_code"]:
            raise Unproven
        conn.exec_driver_sql(f"INSERT INTO {ns}orders (customer_id) VALUES (1)")
        if conn.scalar(text(f"SELECT count(*) FROM {ns}orders WHERE discount_code IS NULL")) != 1:
            raise Unproven
        return edit


def prove(case: Case, engine: Engine) -> dict:
    if case == "schema":
        postgres = engine.dialect.name == "postgresql"
        path, old, new = verify_schema(engine)
        runner = "PostgreSQL temporary table" if postgres else "SQLite in-memory control"
        before = "42703 · undefined column" if postgres else "Missing discount_code"
        after = "Discount persisted and legacy insert accepted"
    else:
        if checks.validate(case, checks.load(case)) != SIGNALS[case]:
            raise Unproven
        path, old, new = candidate(case)
        if checks.validate(case, json.loads(new)) is not None:
            raise Unproven
        runner = "Pydantic · isolated settings"
        before = SIGNALS[case]["error"]
        after = (
            "Valid SKU accepted and malformed SKU rejected"
            if case == "dependency"
            else "Timeout accepted within 1–5000 ms"
        )
    diff = "".join(
        difflib.unified_diff(
            old.splitlines(True),
            new.splitlines(True),
            fromfile="a/" + path if old else "/dev/null",
            tofile="b/" + path,
        )
    )
    return {
        "case": case,
        "path": path,
        "diff": diff,
        "digest": digest([path, old, new]),
        "runner": runner,
        "before": before,
        "after": after,
        "risk": RISKS[case],
        "sources": {file: digest((ROOT / file).read_text()) for file in inputs(case)},
    }
