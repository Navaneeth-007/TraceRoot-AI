import os
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from apps.api.db import Incident, Investigation
from apps.api.investigator import ORDER, investigate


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


class Detail(Summary):
    investigation: InvestigationView


def create_app(engine: Engine | None = None, transport: httpx.BaseTransport | None = None):
    app = FastAPI(title="TraceRoot AI", version="0.1.0")
    if engine is None and (url := os.getenv("DATABASE_URL")):
        engine = create_engine(url, pool_pre_ping=True)
    target = os.getenv("DEMO_URL", "http://127.0.0.1:8001").rstrip("/")

    def session():
        if engine is None:
            raise HTTPException(503, "Database is not configured.")
        with Session(engine, expire_on_commit=False) as db:
            yield db

    Database = Annotated[Session, Depends(session)]

    @app.exception_handler(SQLAlchemyError)
    async def unavailable(request, exc):
        return JSONResponse(status_code=503, content={"detail": "Incident storage unavailable."})

    @app.get("/api/health")
    def health(db: Database):
        db.execute(select(Incident.id, Investigation.finding).outerjoin(Investigation).limit(1))
        return {"status": "ready"}

    @app.get("/api/incidents")
    def incidents(db: Database, limit: Annotated[int, Query(ge=1, le=100)] = 50) -> list[Summary]:
        rows = db.scalars(
            select(Incident).order_by(Incident.created_at.desc(), Incident.id).limit(limit)
        )
        return [Summary.model_validate(row) for row in rows]

    @app.get("/api/incidents/{incident_id}")
    def detail(incident_id: UUID, db: Database) -> Detail:
        row = db.get(Incident, str(incident_id))
        if row is None:
            raise HTTPException(404, "Incident not found.")
        return Detail.model_validate(row)

    @app.post("/api/demo", status_code=201)
    def replay(db: Database) -> Detail:
        try:
            with httpx.Client(transport=transport, timeout=5, trust_env=False) as client:
                response = client.post(target + "/orders", json=ORDER)
        except httpx.HTTPError as exc:
            raise HTTPException(502, "Could not reach the orders fixture.") from exc
        incident = investigate(response)
        db.add(incident)
        db.commit()
        return Detail.model_validate(incident)

    return app


app = create_app()
