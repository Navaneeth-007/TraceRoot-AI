"""Deliberately incompatible order writer. Run only against the demo schema."""

import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError

from fixtures.contracts import checks

FIXTURE = Path(__file__).resolve().parents[1] / "schema-regression"
INSERT = text((FIXTURE / "insert_order.sql").read_text())
app = FastAPI(title="Orders fixture")
engine = (
    create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    if "DATABASE_URL" in os.environ
    else None
)


def database() -> Engine:
    if engine is None:
        raise HTTPException(503, "Fixture database unavailable")
    return engine


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: int = Field(gt=0)
    discount_code: str = Field(max_length=32)
    sku: str = Field(min_length=1, max_length=64)
    quantity: int = Field(gt=0, le=100)


@app.post("/orders", status_code=201)
def create_order(order: Order, db: Annotated[Engine, Depends(database)]):
    try:
        with db.begin() as conn:
            order_id = conn.scalar(INSERT, order.model_dump())
            conn.execute(
                text(
                    "INSERT INTO demo.order_items (order_id, sku, quantity) VALUES (:id, :sku, :quantity)"
                ),
                {"id": order_id, "sku": order.sku, "quantity": order.quantity},
            )
        return {"id": order_id}
    except SQLAlchemyError as exc:
        original = getattr(exc, "orig", None)
        state = getattr(original, "sqlstate", None)
        # Do not return driver text, request data or credentials.
        if state != "42703" or '"discount_code"' not in str(original):
            raise HTTPException(503, "Unexpected database error") from exc
        columns = [c["name"] for c in inspect(db).get_columns("orders", schema="demo")]
        return JSONResponse(
            status_code=500,
            content={
                "sqlstate": state,
                "table": "orders",
                "field": "discount_code",
                "columns": columns,
            },
        )


if __name__ == "__main__":
    with database().begin() as conn:
        for statement in (FIXTURE / "001_orders.sql").read_text().split(";"):
            if statement.strip():
                conn.exec_driver_sql(statement)


@app.post("/checks/{case}")
def contract_check(case: Literal["dependency", "configuration"]):
    failure = checks.validate(case, checks.load(case))
    if failure:
        return JSONResponse(status_code=500, content=failure)
    return {"status": "ok"}
