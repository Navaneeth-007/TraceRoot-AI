"""Append-only incident workflow. Review here never grants GitHub credentials."""

from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from apps.api.db import Event, Incident
from apps.api.diagnosis import rank
from apps.api.proof import ADD, FIXES, Unproven, digest, prove


def anchor(row: Incident) -> str:
    return digest(
        [row.id, row.service, row.title, row.investigation.finding, row.investigation.evidence]
    )


def history(db: Session, row: Incident) -> list[dict]:
    events = db.scalars(select(Event).where(Event.incident_id == row.id).order_by(Event.sequence))
    result = []
    previous = anchor(row)
    for index, event in enumerate(events, 1):
        data = {"sequence": index, "at": event.at, "kind": event.kind, "payload": event.payload}
        if index != event.sequence or digest([previous, data]) != event.checksum:
            raise HTTPException(409, "Evidence integrity check failed.")
        previous = event.checksum
        result.append({**data, "checksum": previous})
    return result


def append(db: Session, row: Incident, events: list, kind: str, payload: dict):
    data = {
        "sequence": len(events) + 1,
        "at": datetime.now(UTC).isoformat(),
        "kind": kind,
        "payload": payload,
    }
    previous = events[-1]["checksum"] if events else anchor(row)
    db.add(Event(incident_id=row.id, checksum=digest([previous, data]), **data))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Concurrent decision. Refresh the incident.") from exc


def advance(db: Session, row: Incident, decision=None, proposal=None):
    events = history(db, row)
    state = events[-1]["kind"] if events else "diagnosed"
    if decision is not None:
        if state != "verified" or events[-1]["payload"]["digest"] != decision.digest:
            raise HTTPException(409, "Review requires the current verified patch.")
        append(db, row, events, decision.action, {"digest": decision.digest})
        return
    if state != "diagnosed":
        raise HTTPException(409, "This run already has a validation result.")
    top = rank(row.investigation.evidence)[0]
    if top["refs"] != [1, 2, 3, 4] or top["missing"]:
        raise HTTPException(409, "Insufficient evidence for a patch.")
    try:
        proof = prove(top["case"], db.get_bind())
    except (Unproven, ValueError, KeyError, OSError):
        append(
            db,
            row,
            events,
            "blocked",
            {"reason": "Isolated controls failed. Recheck the fixture before a new run."},
        )
        return
    if proposal is not None:
        expected = {
            "schema": ADD,
            "configuration": str(FIXES["configuration"]["timeout_ms"]),
            "dependency": FIXES["dependency"]["keyword"],
        }
        if proposal.refs != top["refs"] or proposal.replacement != expected[top["case"]]:
            raise HTTPException(409, "Proposal or citations did not match the isolated control.")
    proof["origin"] = "supplied" if proposal else "local"
    append(db, row, events, "verified", proof)
