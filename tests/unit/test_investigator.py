import httpx
import pytest
from fastapi import HTTPException

from apps.api.investigator import investigate

OBSERVATION = {
    "sqlstate": "42703",
    "table": "orders",
    "field": "discount_code",
    "columns": ["id", "customer_id", "created_at"],
}


@pytest.mark.parametrize(
    "change",
    [
        {"sqlstate": "23505"},
        {"field": "customer_id"},
        {"table": "customers"},
        {"columns": []},
        {"columns": [*OBSERVATION["columns"], "discount_code"]},
        {"columns": ["id", "secret", "created_at"]},
        {"raw": "secret"},
    ],
)
def test_no_unverified_finding_or_raw_data(change):
    with pytest.raises(HTTPException) as error:
        investigate(httpx.Response(500, json=OBSERVATION | change))
    assert error.value.status_code == 502
    assert "secret" not in error.value.detail
