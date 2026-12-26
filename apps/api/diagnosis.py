"""Allowlist telemetry and rank competing explanations by matched observations."""

from typing import Literal

import httpx
from fastapi import HTTPException

from apps.api.db import Incident, Investigation
from apps.api.investigator import investigate

Case = Literal["schema", "dependency", "configuration"]
SIGNALS = {
    "dependency": {"component": "pydantic", "error": "removed-kwargs", "keyword": "regex"},
    "configuration": {"component": "checkout", "error": "greater_than", "timeout_ms": 0},
}
TITLES = {
    "schema": "Order creation failed",
    "dependency": "SKU validator failed to load",
    "configuration": "Checkout timeout rejected",
}
CAUSES = {
    "schema": "Missing database column",
    "dependency": "Removed Pydantic keyword",
    "configuration": "Timeout outside allowed range",
}
# Evidence labels and normalized values are generated locally, never copied from log strings.
FACTS = {
    "dependency": [
        ("Python exception", "PydanticUserError · removed-kwargs"),
        ("SKU validator", "Field(regex=…)"),
        ("Installed contract", "Pydantic v2 requires pattern"),
    ],
    "configuration": [
        ("Settings validator", "greater_than · lower bound excluded"),
        ("Checkout settings", "timeout_ms = 0"),
        ("Timeout contract", "1–5000 ms"),
    ],
}
FINDINGS = {
    "dependency": "The SKU validator passes regex to Pydantic v2. Field now expects pattern.",
    "configuration": "Checkout rejects timeout_ms = 0. The accepted range is 1–5000 ms.",
}


def diagnose(case: Case, response: httpx.Response) -> Incident:
    if case == "schema":
        return investigate(response)
    if response.is_success:
        raise HTTPException(409, "The check succeeded. No regression reproduced.")
    try:
        body = response.json()
    except (ValueError, RecursionError):
        body = None
    expected = SIGNALS[case]
    if (
        response.status_code != 500
        or body != expected
        or any(type(body[k]) is not type(v) for k, v in expected.items())
    ):
        raise HTTPException(502, "The telemetry does not match the selected contract.")
    facts = [("HTTP replay", f"POST /checks/{case} → 500"), *FACTS[case]]
    return Incident(
        title=TITLES[case],
        service="orders-api",
        status="OPEN",
        investigation=Investigation(
            finding=FINDINGS[case],
            evidence=[{"source": source, "value": value} for source, value in facts],
        ),
    )


def rank(evidence: list[dict]) -> list[dict]:
    """Count matching signals. Scores describe coverage, not calibrated probabilities."""
    sources = {
        "schema": ["PostgreSQL", "Order writer", "Schema inspection"],
        **{case: [s for s, _ in rows] for case, rows in FACTS.items()},
    }
    options = []
    for case, labels in sources.items():
        refs = [
            i for i, fact in enumerate(evidence, 1) if fact["source"] in ["HTTP replay", *labels]
        ]
        options.append(
            {
                "case": case,
                "cause": CAUSES[case],
                "refs": refs,
                "missing": [s for s in labels if not any(e["source"] == s for e in evidence)],
            }
        )
    return sorted(options, key=lambda item: -len(item["refs"]))
