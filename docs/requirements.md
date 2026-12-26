# Incident contract

TraceRoot investigates three controlled FastAPI failures using synthetic data.
Every new run has a unique ID. The service persists only allowlisted observations
and keeps the original incident open after validating a candidate. A healthy or
unrecognized response creates no incident.

## Acceptance checks

| User story | Observable result | Automated gate |
| --- | --- | --- |
| Investigate an incoming signal | Only the fixed service, status 500 and one of three cases can trigger a replay | integration/test_api.py |
| Compare causes | The leading hypothesis cites E1–E4. Alternatives expose the missing signals | scripts/evaluate.py and dashboard.e2e.mjs |
| Review a proposed repair | An isolated failure precedes the passing control. A blocked run exposes no patch | test_api.py and tests/e2e/stack.py |
| Preserve the target | A second real order still fails after validation. The candidate revision upgrades and downgrades in isolation | stack.py and control.mjs |
| Limit model authority | A mismatched edit or omitted citation fails without retaining the response | test_operator_and_draft_boundary |
| Decide once | Only the verified digest is reviewable. Replay conflicts and integrity failures stop the operation | test_proof_and_single_review and test_tamper_detected |
| Hand off to GitHub | Pinned source comparison, local approval and separate operator confirmation precede draft creation | scripts/verify_remote.py for reads and mock transport for writes |

## Local HTTP API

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


## Public demo limits

The [public deployment](architecture.md#public-demo) supports the same three built-in scenarios and a separate stateless SQL inspector. The frontend supplies a random session header to the incident routes. Cross-session reads and decisions return 404. Missing session keys return 403. The signal endpoint and external proposals are disabled. Public reviews have no external effects. Rate-limited requests return 429 and oversized requests return 413.

## Repository inspection

POST /api/repositories/analyze accepts a public GitHub URL or `bundled`, bounded error text, an optional full commit SHA and a column type from text, integer or boolean. It returns citations for a unique simple SQL INSERT and matching CREATE TABLE when the named column is absent. Unsupported cases return 422. Remote reads may return 503 when GitHub limits requests.

POST /api/repositories/validate repeats inspection at the supplied revision, reproduces SQLSTATE 42703 in a temporary PostgreSQL table, and tests the candidate column addition. It returns a suggested SQL statement. No remote code is executed and no target is modified. Input errors and source text are not stored in incident history.

For direct file reads, supply a full commit SHA and two distinct relative SQL paths in the `files` field.
