import os
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, computed_field, field_validator
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from apps.api import repositories
from apps.api.db import Event, Incident, Investigation
from apps.api.diagnosis import Case, diagnose, rank
from apps.api.investigator import ORDER
from apps.api.public import RETENTION, protect, prune
from apps.api.workflow import advance, append, history


class Evidence(BaseModel):
    source: str
    value: str


class InvestigationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    finding: str
    evidence: list[Evidence]


class Summary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    title: str
    status: str
    service: str

    @field_validator("created_at")
    @classmethod
    def as_utc(cls, value: datetime):
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


class Signal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case: Case
    service: Literal["orders-api"]
    status: Literal[500]


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    replacement: str
    refs: list[int]


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["approved", "rejected"]
    digest: str


class Detail(Summary):
    events: list[dict] = []

    @computed_field
    @property
    def hypotheses(self) -> list[dict]:
        return rank([e.model_dump() for e in self.investigation.evidence])

    investigation: InvestigationView


def create_app(
    engine: Engine | None = None,
    transport: httpx.BaseTransport | None = None,
    *,
    public: bool = False,
):
    app = FastAPI(
        title="TraceRoot AI", version="1.1.0", openapi_url=None if public else "/openapi.json"
    )
    if public:
        protect(app)
    next_cleanup = 0.0
    if engine is None and (url := os.getenv("DATABASE_URL")):
        engine = create_engine(url, pool_pre_ping=True)
    target = os.getenv("DEMO_URL", "http://127.0.0.1:8001").rstrip("/")

    def session(request: Request):
        nonlocal next_cleanup
        if engine is None:
            raise HTTPException(503, "Database is not configured.")
        with Session(engine, expire_on_commit=False) as db:
            db.info["scope"] = (
                request.state.scope if public and request.url.path != "/api/health" else None
            )
            if public and monotonic() >= next_cleanup:
                next_cleanup = monotonic() + 60
                prune(db)
            yield db

    def visible(db: Session):
        query = select(Incident).where(Incident.scope == db.info["scope"])
        if public:
            query = query.where(Incident.created_at >= datetime.now(UTC) - RETENTION)
        return query

    Database = Annotated[Session, Depends(session)]

    @app.exception_handler(SQLAlchemyError)
    async def unavailable(request, exc):
        return JSONResponse(status_code=503, content={"detail": "Incident storage unavailable."})

    @app.post("/api/repositories/analyze")
    def analyze_repository(body: repositories.Request):
        return repositories.inspect(body)

    @app.post("/api/repositories/validate")
    def validate_repository(body: repositories.Request, db: Database):
        return repositories.validate(body, db.get_bind())

    @app.get("/api/health")
    def health(db: Database):
        db.execute(select(Incident.id, Investigation.finding).outerjoin(Investigation).limit(1))
        db.execute(select(Event.checksum).limit(1))
        return {"status": "ready"}

    @app.get("/api/incidents")
    def incidents(db: Database, limit: Annotated[int, Query(ge=1, le=100)] = 50) -> list[Summary]:
        rows = db.scalars(
            visible(db).order_by(Incident.created_at.desc(), Incident.id).limit(limit)
        )
        return [Summary.model_validate(row) for row in rows]

    def lookup(incident_id: UUID, db: Database) -> Incident:
        row = db.scalar(visible(db).where(Incident.id == str(incident_id)))
        if row is None:
            raise HTTPException(404, "Incident not found.")
        return row

    def view(row: Incident, db: Database) -> Detail:
        return Detail.model_validate(row).model_copy(update={"events": history(db, row)})

    @app.get("/api/incidents/{incident_id}")
    def detail(incident_id: UUID, db: Database) -> Detail:
        return view(lookup(incident_id, db), db)

    @app.post("/api/incidents/{incident_id}/validate")
    def validate(incident_id: UUID, db: Database, proposal: Proposal | None = None) -> Detail:
        row = lookup(incident_id, db)
        advance(db, row, proposal=proposal)
        return view(row, db)

    @app.post("/api/incidents/{incident_id}/review")
    def review(incident_id: UUID, decision: Decision, db: Database) -> Detail:
        row = lookup(incident_id, db)
        advance(db, row, decision)
        return view(row, db)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse(status_code=422, content={"detail": "Invalid request."})

    def run(case: Case, db: Database, source: str = "demo") -> Detail:
        try:
            with httpx.Client(transport=transport, timeout=5, trust_env=False) as client:
                path = "/orders" if case == "schema" else "/checks/" + case
                with client.stream(
                    "POST",
                    target + path,
                    json=ORDER if case == "schema" else None,
                    headers={"Accept-Encoding": "identity"},
                ) as upstream:
                    if upstream.headers.get("content-encoding", "identity") != "identity":
                        raise HTTPException(502, "Unsupported response encoding.")
                    data = bytearray()
                    for chunk in upstream.iter_bytes():
                        if len(data) + len(chunk) > 4096:
                            raise HTTPException(502, "Oversized fixture response.")
                        data.extend(chunk)
                    response = httpx.Response(upstream.status_code, content=bytes(data))
        except httpx.HTTPError as exc:
            raise HTTPException(502, "Could not reach the orders fixture.") from exc
        incident = diagnose(case, response)
        incident.scope = db.info["scope"]
        db.add(incident)
        db.flush()
        append(db, incident, [], "diagnosed", {"case": case, "source": source})
        return view(incident, db)

    @app.post("/api/demo", status_code=201)
    def replay(db: Database, case: Case = "schema") -> Detail:
        return run(case, db)

    @app.post("/api/signals", status_code=201)
    def ingest(signal: Signal, db: Database) -> Detail:
        # A signal only selects a fixed probe. It cannot assert a diagnosis.
        return run(signal.case, db, "signal")

    if public:
        dist = Path(__file__).resolve().parents[1] / "web" / "dist"
        app.mount("/", StaticFiles(directory=dist, html=True, check_dir=False))
    return app


app = create_app(public=os.getenv("TRACEROOT_PUBLIC") == "1")
