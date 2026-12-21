"""AI -> backend ingestion. The backend is authoritative: it validates the contract, checks references,
dedupes on idempotency_key, and records an audit row in the same transaction (INV-14).
It creates AI events only - never incidents or municipal outcomes (INV-03, INV-07)."""
import datetime
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from integrations import contracts
from middleware.errors import ApiError
from models import AiEvent, AiModel, EventEvidence, EvidenceAsset, ProcessingRun
from repositories import intelligence as repo
from services import audit


def _ts(value: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))


def register_model(s: Session, client: str, d: dict) -> tuple[AiModel, bool]:
    existing = repo.get_model_by_identity(s, d["name"], d["version"], d["weights_sha256"])
    if existing:
        return existing, False
    m = AiModel(id=d.get("id") or uuid.uuid4(), name=d["name"], version=d["version"],
                weights_sha256=d["weights_sha256"], task=d.get("task", "detection"))
    s.add(m)
    try:
        s.flush()
    except IntegrityError:
        s.rollback()
        raise ApiError(409, "model_id_conflict", "A different model already uses this id")
    audit.record(s, action="ai.model_registered", classification="system", actor_label=client,
                 entity_type="model", entity_id=m.id, details={"name": m.name, "version": m.version})
    s.commit()
    return m, True


def register_run(s: Session, client: str, d: dict) -> tuple[ProcessingRun, bool]:
    existing = repo.get_run(s, d["id"])
    if existing:
        return existing, False
    source = repo.get_source(s, d["source_id"])
    if source is None:
        raise ApiError(422, "unknown_source", "source_id is not registered", {"source_id": str(d["source_id"])})
    if source.source_type != d["source_type"]:                         # INV-12
        raise ApiError(422, "source_type_mismatch", "Run source_type differs from the registered source",
                       {"registered": source.source_type, "sent": d["source_type"]})
    if repo.get_model(s, d["model_id"]) is None:
        raise ApiError(422, "unknown_model", "model_id is not registered")
    run = ProcessingRun(id=d["id"], source_id=d["source_id"], model_id=d["model_id"], source_type=d["source_type"],
                        status="running", started_at=d["started_at"], config=d.get("config"))
    s.add(run)
    audit.record(s, action="ai.run_registered", classification="system", actor_label=client,
                 entity_type="processing_run", entity_id=run.id, details={"source_type": run.source_type})
    s.commit()
    return run, True


def finish_run(s: Session, client: str, run_id: uuid.UUID, d: dict) -> ProcessingRun:
    run = repo.get_run(s, run_id)
    if run is None:
        raise ApiError(404, "not_found", "Unknown processing run")
    run.status, run.ended_at, run.avg_fps = d["status"], d["ended_at"], d.get("avg_fps")
    audit.record(s, action="ai.run_finished", classification="system", actor_label=client,
                 entity_type="processing_run", entity_id=run.id, details={"status": run.status})
    s.commit()
    return run


def ingest_event(s: Session, client: str, payload) -> tuple[AiEvent, bool]:
    """Returns (event, created). A replay returns the ORIGINAL event with created=False."""
    errs = contracts.errors("ai_event", payload)
    if errs:
        raise ApiError(422, "contract_violation", "Payload does not match ai_event v1", errs)
    key = uuid.UUID(payload["idempotency_key"])
    existing = repo.get_event_by_key(s, key)
    if existing:
        return existing, False

    run_id, source_id, model_id = (uuid.UUID(payload[k]) for k in ("processing_run_id", "source_id", "model_id"))
    run = repo.get_run(s, run_id)
    if run is None:
        raise ApiError(422, "unknown_run", "processing_run_id is not registered")
    if run.source_id != source_id or run.model_id != model_id:
        raise ApiError(422, "run_mismatch", "source_id/model_id do not belong to this processing run")
    if run.source_type != payload["source_type"]:                      # INV-12
        raise ApiError(422, "source_type_mismatch", "Event source_type differs from its run",
                       {"run": run.source_type, "event": payload["source_type"]})

    ev = AiEvent(idempotency_key=key, schema_version=payload["schema_version"], run_id=run_id, source_id=source_id,
                 model_id=model_id, source_type=payload["source_type"], event_type=payload["event_type"],
                 status="pending_review", started_at=_ts(payload["started_at"]),
                 ended_at=_ts(payload["ended_at"]) if payload.get("ended_at") else None,
                 zone_id=uuid.UUID(payload["zone_id"]) if payload.get("zone_id") else None,
                 score=payload["score"], reasoning=payload["reasoning"], track_refs=payload.get("track_refs"),
                 evidence_complete=payload["evidence_complete"], is_manual=False)
    s.add(ev)
    try:
        s.flush()
    except IntegrityError:
        s.rollback()                                                    # lost a race with an identical replay
        dup = repo.get_event_by_key(s, key)
        if dup:
            return dup, False
        raise ApiError(422, "reference_error", "A referenced id (e.g. zone_id) does not exist")
    for e in payload["evidence"]:
        asset = repo.get_asset_by_path(s, e["path"])
        if asset and asset.sha256 != e["sha256"]:
            s.rollback()
            raise ApiError(409, "evidence_conflict", "Evidence path already registered with a different hash",
                           {"path": e["path"]})
        if asset is None:
            asset = EvidenceAsset(kind=e["kind"], relative_path=e["path"], sha256=e["sha256"],
                                  size_bytes=e["bytes"], captured_at=_ts(e["captured_at"]))
            s.add(asset)
            s.flush()
        s.add(EventEvidence(event_id=ev.id, asset_id=asset.id))
    audit.record(s, action="ai.event_ingested", classification="system", actor_label=client,
                 entity_type="ai_event", entity_id=ev.id,
                 details={"event_type": ev.event_type, "source_type": ev.source_type, "score": ev.score,
                          "evidence_complete": ev.evidence_complete})
    s.commit()
    return ev, True


def record_health(s: Session, client: str, d: dict):
    row = repo.add_health(s, component=d["component"], source_id=d.get("source_id"), status=d["status"],
                          detail=d.get("detail"), period_start=d.get("period_start"), period_end=d.get("period_end"))
    s.commit()
    return row
