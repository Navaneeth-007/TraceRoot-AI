"""Deterministic evaluation corpus. No network, customer logs or external models."""

import json
from statistics import median
from time import perf_counter_ns

import httpx
from fastapi import HTTPException
from sqlalchemy import create_engine

from apps.api.diagnosis import diagnose, rank
from apps.api.proof import prove

EXPECTED = {
    "schema": {
        "sqlstate": "42703",
        "field": "discount_code",
        "table": "orders",
        "columns": ["id", "customer_id", "created_at"],
    },
    "configuration": {"component": "checkout", "error": "greater_than", "timeout_ms": 0},
    "dependency": {"component": "pydantic", "error": "removed-kwargs", "keyword": "regex"},
}


def evaluate():
    results = []
    for case, facts in EXPECTED.items():
        start = perf_counter_ns()
        item = diagnose(case, httpx.Response(500, json=facts))
        top = rank(item.investigation.evidence)[0]
        elapsed = perf_counter_ns() - start
        if top["case"] != case or top["refs"] != [1, 2, 3, 4]:
            raise RuntimeError(f"Incorrect diagnosis for {case}")
        other_cases = [body for name, body in EXPECTED.items() if name != case]
        invalid = [(200, facts), (503, facts), (500, {}), (500, facts | {"unexpected": "discard"})]
        invalid += [(500, body) for body in other_cases]
        invalid += [(500, facts | {key: None}) for key in facts]
        for status, body in invalid:
            try:
                diagnose(case, httpx.Response(status, json=body))
            except HTTPException as error:
                if error.status_code != (409 if status == 200 else 502):
                    raise
            else:
                raise RuntimeError(f"False positive for {case}")
        control = prove(case, create_engine("sqlite://"))
        results.append(
            {
                "case": case,
                "top": top["cause"],
                "refs": top["refs"],
                "rejected": len(invalid),
                "runner": control["runner"],
                "before": control["before"],
                "after": control["after"],
                "analysis_ns": elapsed,
            }
        )
    return results


if __name__ == "__main__":
    runs = [evaluate() for _ in range(20)]
    rows = runs[-1]
    for i, row in enumerate(rows):
        ns = median(r[i]["analysis_ns"] for r in runs)
        del row["analysis_ns"]
        row["median_analysis_us"] = round(ns / 1000, 1)
    print(
        json.dumps(
            {
                "iterations": len(runs),
                "distinct_positives": len(rows),
                "distinct_negatives": sum(row["rejected"] for row in rows),
                "results": rows,
            },
            indent=2,
        )
    )
