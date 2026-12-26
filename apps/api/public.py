"""Single-worker demo policy. Only the synthetic replay and review UI are public."""

import hashlib
import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from apps.api.db import Event, Incident, Investigation

RETENTION = timedelta(hours=1)
SESSION = re.compile(r"[a-f0-9]{64}")
MAX_BODY = 1024


def prune(db: Session):
    expired = select(Incident.id).where(
        Incident.scope.is_not(None), Incident.created_at < datetime.now(UTC) - RETENTION
    )
    for table in (Event, Investigation):
        db.execute(delete(table).where(table.incident_id.in_(expired)))
    db.execute(delete(Incident).where(Incident.id.in_(expired)))
    db.commit()


class Quotas:
    """Per-session allowance plus a process-wide ceiling, even with rotating keys."""

    def __init__(self):
        self.minute = -1
        self.counts = Counter()

    def allow(self, scope: str, write: bool) -> bool:
        minute = int(monotonic() // 60)
        if minute != self.minute:
            self.minute = minute
            self.counts.clear()
        shared = ("all", write)
        own = (scope, write)
        if self.counts[shared] >= (180 if write else 900) or self.counts[own] >= (
            30 if write else 120
        ):
            return False
        self.counts[shared] += 1
        self.counts[own] += 1
        return True


def protect(app: FastAPI):
    quotas = Quotas()

    @app.middleware("http")
    async def public_access(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/") and path != "/api/health":
            if (
                path != "/api/demo"
                and path != "/api/incidents"
                and not path.startswith("/api/incidents/")
                and path not in ("/api/repositories/analyze", "/api/repositories/validate")
            ):
                return JSONResponse({"detail": "Unavailable in public mode."}, 404)
            token = request.headers.get("x-traceroot-session", "")
            if (
                not SESSION.fullmatch(token)
                or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            ):
                return JSONResponse({"detail": "Open a new demo session."}, 403)
            key = hashlib.sha256(token.encode()).hexdigest()
            request.state.scope = key
            if not quotas.allow(key, request.method != "GET"):
                return JSONResponse(
                    {"detail": "Rate limit reached. Retry in a minute."},
                    429,
                    headers={"Retry-After": "60"},
                )
            # The only public payload is a bounded review decision.
            limit = 4096 if path.startswith("/api/repositories/") else MAX_BODY
            length = request.headers.get("content-length", "0")
            if (
                "transfer-encoding" in request.headers
                or not re.fullmatch(r"[0-9]{1,5}", length)
                or int(length) > limit
            ):
                return JSONResponse({"detail": "Request too large."}, 413)
            if (
                request.method == "POST"
                and path not in ("/api/repositories/analyze", "/api/repositories/validate")
                and not path.endswith("/review")
                and await request.body()
            ):
                return JSONResponse({"detail": "Public demos use fixed inputs."}, 400)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
        )
        return response
