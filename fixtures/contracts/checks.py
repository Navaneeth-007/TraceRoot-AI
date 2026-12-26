"""Controlled failures shared by the FastAPI target and isolated regression controls."""

import json
from pathlib import Path
from typing import Annotated

from pydantic import Field, PydanticUserError, TypeAdapter, ValidationError

ROOT = Path(__file__).parent


def load(case: str) -> dict:
    return json.loads((ROOT / f"{case}.json").read_text())


def validate(case: str, settings: dict) -> dict | None:
    if case == "dependency":
        # Exercise a real Pydantic v1 -> v2 breaking change.
        keyword = settings["keyword"]
        try:
            constraint = Field(**{keyword: "^[A-Z]+-[0-9]+$"})
        except PydanticUserError as exc:
            if keyword == "regex" and exc.code == "removed-kwargs":
                return {"component": "pydantic", "error": exc.code, "keyword": keyword}
            raise
        sku = TypeAdapter(Annotated[str, constraint])
        sku.validate_python("BOOK-01")
        try:
            sku.validate_python("invalid")
        except ValidationError:
            return None
        raise ValueError("SKU validation was lost")
    if case == "configuration":
        timeout = TypeAdapter(Annotated[int, Field(gt=0, le=5000, strict=True)])
        try:
            timeout.validate_python(settings["timeout_ms"])
        except ValidationError as exc:
            if exc.errors()[0]["type"] == "greater_than" and settings["timeout_ms"] == 0:
                return {"component": "checkout", "error": "greater_than", "timeout_ms": 0}
            raise
        return None
    raise ValueError("Unknown contract")
