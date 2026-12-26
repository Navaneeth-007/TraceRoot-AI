import json
from pathlib import Path

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError

from apps.api.db import Incident, Investigation

ORDER = json.loads(
    (Path(__file__).resolve().parents[2] / "fixtures/schema-regression/order.json").read_text()
)


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sqlstate: str
    table: str
    field: str
    columns: list[str]


def investigate(response: httpx.Response) -> Incident:
    if response.is_success:
        raise HTTPException(409, "The order succeeded. No regression reproduced.")
    if response.status_code != 500:
        raise HTTPException(502, "The orders service returned an unexpected response.")
    try:
        result = Observation.model_validate_json(response.content)
    except ValidationError as exc:
        raise HTTPException(502, "The fixture supplied no usable evidence.") from exc

    if (
        result.sqlstate != "42703"
        or (result.table, result.field) != ("orders", "discount_code")
        or sorted(result.columns) != ["created_at", "customer_id", "id"]
    ):
        raise HTTPException(502, "The observations do not match the schema regression.")

    evidence = [
        {"source": "HTTP replay", "value": f"POST /orders → {response.status_code}"},
        {"source": "PostgreSQL", "value": f"SQLSTATE {result.sqlstate} · undefined column"},
        {"source": "Order writer", "value": f"{result.table}.{result.field}"},
        {"source": "Schema inspection", "value": ", ".join(result.columns)},
    ]
    return Incident(
        title="Order creation failed",
        service="orders-api",
        status="OPEN",
        investigation=Investigation(
            finding="The order writer expects orders.discount_code. The deployed orders table has no such column.",
            evidence=evidence,
        ),
    )
