# Week 1 acceptance criteria

A developer sees checkout fail after deployment. They need to reproduce the failure,
identify the contract mismatch, and share verifiable observations without exposing
customer data. The first target is a controlled FastAPI orders service.

| Day | Outcome | Acceptance check |
| --- | --- | --- |
| 1 | Scope and trust boundaries | Review this document and architecture.md |
| 2 | Versionable project | Git on main, ignored secrets and generated files, contributor guide |
| 3 | Reproducer | A valid order fails with HTTP 500 and PostgreSQL 42703. A corrected temporary schema accepts the same order. |
| 4 | Incident service | A run receives a unique ID. List newest first, reload by ID, return 404 for unknown IDs. Data survives API restart. |
| 5 | Investigation | Preserve the request outcome, SQLSTATE, expected field and observed columns with source labels. Reject unrelated failures. |
| 6 | Developer dashboard | Run the demo, select history, inspect and copy evidence. Handle empty, loading and offline states. |
| 7 | Reproducibility | Compose startup, API and browser checks, CI definition and a dated record distinguishing executed and pending checks |

A successful investigation means the mismatch was observed. The incident remains
open. A healthy target or an unrecognized failure must never generate a confirmed
schema incident. Prior runs are immutable. Only synthetic data is in scope.

## Later milestones

Connect one authorized GitHub repository, ingest sanitized telemetry, rank hypotheses,
run isolated reproductions, validate a candidate fix against regression tests and
request human approval before drafting a PR. Dependency and configuration scenarios,
LangGraph orchestration, model evaluation and full OpenTelemetry export are deferred.

## Release acceptance checks

The first milestone above is historical. The release extends the same incident contract. The three supported failures are deliberately narrow and independently reproducible.

| User story | Observable result | Automated gate |
| --- | --- | --- |
| Investigate an incoming signal | Only the fixed service, status 500 and one of three cases can trigger a replay | integration/test_api.py |
| Compare causes | The leading hypothesis cites E1–E4. Alternatives expose the missing signals | scripts/evaluate.py and dashboard.e2e.mjs |
| Review a proposed repair | An isolated failure precedes the passing control. A blocked run exposes no patch | test_api.py and tests/e2e/stack.py |
| Preserve the target | A second real order still fails after validation. The candidate revision upgrades and downgrades in isolation | stack.py and control.mjs |
| Limit model authority | A mismatched edit or omitted citation fails without retaining the response | test_operator_and_draft_boundary |
| Decide once | Only the verified digest is reviewable. Replay conflicts and integrity failures stop the operation | test_proof_and_single_review and test_tamper_detected |
| Hand off to GitHub | Pinned source comparison, local approval and separate operator confirmation precede draft creation | scripts/verify_remote.py for reads and mock transport for writes |

### HTTP surface

All routes below start with `/api`. Details include the immutable investigation, ranked hypotheses and an ordered events array. The original incident remains OPEN until a separate deployment and recovery process resolves it.

| Method and path | Input and outcome |
| --- | --- |
| GET /health | 200 when all three storage tables can be queried, otherwise 503 |
| POST /demo | Query parameter `case` defaults to schema. Also accepts dependency and configuration. Returns 201 on a confirmed regression |
| POST /signals | JSON with exactly service, status and case as shown in README. Returns 201 after independent replay |
| GET /incidents | Newest first, default limit 50, range 1–100 |
| GET /incidents/{id} | UUID lookup with checksum verification. Unknown ID returns 404 |
| POST /incidents/{id}/validate | Empty body for local templates or a JSON proposal with replacement and integer refs. Returns the updated detail. Check the last event for verified or blocked |
| POST /incidents/{id}/review | JSON action approved or rejected plus the verified digest. A stale or repeated decision returns 409 |

Invalid input returns 422. Healthy targets return 409. Unexpected outcomes, oversized observations or unreachable fixtures return 502. These paths create no incident. Proposal mismatches return 409 and allow a new validation attempt. A blocked control is final for that run.

### Deliberate scope

The synchronous state machine covers one allowlisted repository. Open-ended repository repair, general log parsing, LangGraph scheduling, full OpenTelemetry export, production authentication and automatic deployment are outside this demo. No claim is made about arbitrary incident accuracy or model superiority.
