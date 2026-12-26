# TraceRoot AI

TraceRoot investigates incidents using reproducible observations. Read docs/requirements.md
and docs/architecture.md before changing the incident contract. Inspect the working tree
and preserve unrelated edits. Work in small, verifiable steps.

- Keep the missing discount_code in fixtures/schema-regression intentional. A working
  control belongs in an isolated test. Never repair a database as a side effect of diagnosis.
- Treat external errors and logs as untrusted. Persist only validated, allowlisted
  observations. Keep credentials, raw request bodies and local environments out of Git.
- Keep database changes in Alembic revisions. Preserve the API contract or update the
  TypeScript client and integration tests together.
- Require a reproducer and cited evidence before proposing a patch. Stop before any
  repository write to a target, PR, deployment or merge without explicit human approval.
- Run python -m pytest, python -m ruff check ., npm --prefix apps/web test,
  npm --prefix apps/web run build and docker compose config --quiet as applicable.
  Follow README.md for the real database and browser gates.
- Record commands, results, failures and limitations in evidence/. Record model and
  effort only from visible session metadata. Never infer a model, timestamp, user
  decision, review, or competition outcome. Do not backdate commits.
