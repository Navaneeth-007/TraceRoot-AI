"""Live stack acceptance test. Run from the project root after Compose is ready."""

import json
import sys
from pathlib import Path

import httpx

base = "http://127.0.0.1:5173/api"
with httpx.Client(timeout=10, trust_env=False) as client:
    if len(sys.argv) == 2:
        previous = client.get(f"{base}/incidents/{sys.argv[1]}").raise_for_status().json()
        assert previous["id"] == sys.argv[1]
        assert "42703" in previous["investigation"]["evidence"][1]["value"]
        print("Incident survived restart", previous["id"])
    else:
        order = json.loads(Path("fixtures/schema-regression/order.json").read_text())
        result = client.post("http://127.0.0.1:8001/orders", json=order)
        assert result.status_code == 500, result.status_code
        assert result.json() == {
            "sqlstate": "42703",
            "field": "discount_code",
            "table": "orders",
            "columns": ["id", "customer_id", "created_at"],
        }
        created = client.post(f"{base}/demo")
        assert created.status_code == 201, created.status_code
        record = created.json()
        assert len(record["investigation"]["evidence"]) == 4
        assert client.get(f"{base}/incidents").json()[0]["id"] == record["id"]
        assert client.get(f"{base}/incidents/{record['id']}").json() == record
        print(record["id"])
        for case in ("dependency", "configuration", "schema"):
            item = client.post(f"{base}/demo?case={case}").raise_for_status().json()
            path = f"{base}/incidents/{item['id']}"
            validated = client.post(path + "/validate").raise_for_status().json()
            event = validated["events"][-1]
            assert event["kind"] == "verified" and event["payload"]["case"] == case
            if case == "schema":
                assert event["payload"]["runner"] == "PostgreSQL temporary table"
                assert "42703" in event["payload"]["before"]
            decision = {"action": "rejected", "digest": event["payload"]["digest"]}
            assert (
                client.post(path + "/review", json=decision).json()["events"][-1]["kind"]
                == "rejected"
            )
            assert client.post(path + "/review", json=decision).status_code == 409
        # Validation must leave the real target failing.
        assert client.post("http://127.0.0.1:8001/orders", json=order).status_code == 500
