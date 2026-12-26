"""Operator-only Codex proposal and GitHub handoff. No credentials in the web API."""

import argparse
import base64
import json
import os
import subprocess
import tempfile
from pathlib import Path
from uuid import UUID

import httpx
from sqlalchemy import create_engine

from apps.api.diagnosis import SIGNALS, TITLES, diagnose
from apps.api.proof import ROOT, candidate, digest, prove

REPO = "Navaneeth-007/TraceRoot-AI"
API = "http://127.0.0.1:8000/api/incidents/"
SCHEMA_SIGNAL = {
    "sqlstate": "42703",
    "field": "discount_code",
    "table": "orders",
    "columns": ["id", "customer_id", "created_at"],
}


def require(ok, reason="Inconsistent verification record"):
    if not ok:
        raise ValueError(reason)


def trusted_case(item):
    # Rebuild the trusted vocabulary. Never interpolate received log text into a prompt or PR.
    case = next((k for k, v in TITLES.items() if v == item["title"]), None)
    require(case is not None)
    expected = diagnose(case, httpx.Response(500, json=SIGNALS.get(case, SCHEMA_SIGNAL)))
    require(item["investigation"]["evidence"] == expected.investigation.evidence)
    require(item["investigation"]["finding"] == expected.investigation.finding)
    return case


def propose(item):
    case = trusted_case(item)
    require(
        not item["events"] or item["events"][-1]["kind"] == "diagnosed",
        "Select an unvalidated incident",
    )
    # Prevent model invocation unless an independent control reproduces the failure.
    prove(case, create_engine("sqlite://"))
    instructions = {
        "schema": "Return a single PostgreSQL ALTER TABLE statement for demo.orders. Use ADD COLUMN with nullable text, no semicolon.",
        "dependency": "Return only the replacement Pydantic v2 keyword for the SKU constraint.",
        "configuration": "Return the timeout in ms as digits. Our checkout latency budget is 1.5 seconds.",
    }
    prompt = (
        "Do not use tools. Propose the smallest repair using only these observed facts. "
        "Cite every supporting fact by its one-based number in ascending order. "
        + instructions[case]
        + "\n"
        + json.dumps(item["investigation"]["evidence"])
    )
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["replacement", "refs"],
        "properties": {
            "replacement": {"type": "string"},
            "refs": {"type": "array", "items": {"type": "integer"}},
        },
    }
    with tempfile.TemporaryDirectory() as directory:
        schema_file = Path(directory) / "schema.json"
        schema_file.write_text(json.dumps(schema))
        result = Path(directory) / "proposal.json"
        subprocess.run(
            [
                "codex",
                "exec",
                "--sandbox",
                "read-only",
                "--skip-git-repo-check",
                "--ephemeral",
                "--output-schema",
                str(schema_file),
                "-o",
                str(result),
                "-",
            ],
            input=prompt,
            cwd=directory,
            text=True,
            check=True,
            timeout=120,
            env={
                k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "TMPDIR", "CODEX_HOME")
            },
            stdout=subprocess.DEVNULL,
        )
        return json.loads(result.read_text())


def compare_sources(gh, head, files):
    for file in set(files) | {
        "fixtures/demo-fastapi/orders.py",
        "apps/api/requirements.txt",
        "apps/api/proof.py",
    }:
        remote = gh.get(f"/contents/{file}", params={"ref": head}).raise_for_status().json()
        require(
            remote["type"] == "file"
            and base64.b64decode(remote["content"]) == (ROOT / file).read_bytes(),
            "GitHub sources differ from the tested checkout",
        )


def prepare(item, gh):
    case = trusted_case(item)
    events = item["events"]
    require(
        [e["kind"] for e in events]
        in (["diagnosed", "verified", "approved"], ["verified", "approved"]),
        "Local approval required",
    )
    proof = events[-2]["payload"]
    # Recompute the edit, its source digests and local controls independently.
    local = prove(case, create_engine("sqlite://"))
    for field in ("digest", "sources", "diff", "case", "path"):
        require(proof[field] == local[field])
    require(events[-1]["payload"]["digest"] == local["digest"])
    if case == "schema":
        require(proof["runner"] == "PostgreSQL temporary table", "PostgreSQL validation required")
    base = gh.get("/commits/main").raise_for_status().json()
    head = base["sha"]
    path, old, new = candidate(case)
    compare_sources(gh, head, local["sources"])
    if not old:
        exists = gh.get(f"/contents/{path}", params={"ref": head})
        require(exists.status_code == 404, "Candidate destination is not empty")
    incident = str(UUID(item["id"]))
    token = digest([REPO, head, incident, local["digest"], events[-1]["checksum"]])
    return {
        "head": head,
        "tree": base["commit"]["tree"]["sha"],
        "path": path,
        "content": new,
        "token": token,
        "branch": "traceroot/" + incident,
        "title": "Fix " + TITLES[case].lower(),
        "body": f"Incident {incident}\n\n{item['investigation']['finding']}\n\n"
        + "\n".join(
            f"- E{i} · {e['source']} — {e['value']}"
            for i, e in enumerate(item["investigation"]["evidence"], 1)
        )
        + f"\n\nControl: {local['after']}.\n\n{local['risk']}\n\nPatch digest: {local['digest']}",
        "diff": local["diff"],
    }


def publish(plan, gh, approval):
    require(approval == plan["token"], "Review token missing or stale. Preview again.")
    require(gh.get("/commits/main").raise_for_status().json()["sha"] == plan["head"], "Base moved")

    def post(path, **data):
        return gh.post(path, json=data).raise_for_status().json()

    tree = post(
        "/git/trees",
        base_tree=plan["tree"],
        tree=[{"path": plan["path"], "type": "blob", "mode": "100644", "content": plan["content"]}],
    )
    commit = post("/git/commits", tree=tree["sha"], parents=[plan["head"]], message=plan["title"])
    # Only create a fresh branch. A duplicate ref fails without moving the existing one.
    post("/git/refs", ref="refs/heads/" + plan["branch"], sha=commit["sha"])
    return post(
        "/pulls",
        head=plan["branch"],
        base="main",
        title=plan["title"],
        body=plan["body"],
        draft=True,
    )["html_url"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("incident", type=UUID)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--codex", action="store_true", help="Generate a constrained repair before validation"
    )
    group.add_argument(
        "--publish", metavar="TOKEN", help="Explicitly authorize a new branch and draft PR"
    )
    args = parser.parse_args()
    with httpx.Client(timeout=15, trust_env=False) as client:
        url = API + str(args.incident)
        item = client.get(url).raise_for_status().json()
        require(item["id"] == str(args.incident))
        if args.codex:
            response = client.post(url + "/validate", json=propose(item)).raise_for_status().json()
            require(response["events"][-1]["kind"] == "verified", "Proposal blocked")
            print("Verified. Refresh the dashboard to review.")
            return
    token = os.getenv("TRACEROOT_GITHUB_TOKEN")
    if args.publish:
        require(token, "Provide a scoped TRACEROOT_GITHUB_TOKEN to the operator only")
    headers = {"Authorization": "Bearer " + token} if token else {}
    with httpx.Client(
        base_url=f"https://api.github.com/repos/{REPO}",
        headers=headers,
        timeout=15,
        trust_env=False,
    ) as gh:
        plan = prepare(item, gh)
        print(REPO, plan["head"], plan["branch"], plan["diff"], sep="\n")
        if not args.publish:
            print("Read-only preview. Approval token:", plan["token"])
        else:
            print(publish(plan, gh, args.publish))


if __name__ == "__main__":
    try:
        main()
    except (httpx.HTTPError, subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
        raise SystemExit(
            f"Stopped ({type(exc).__name__}). Check the incident, tools and GitHub branch before retrying."
        ) from None
