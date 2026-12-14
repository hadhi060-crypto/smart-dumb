import uuid

from flask_smorest import Blueprint

from database.session import get_session
from middleware.errors import ApiError
from repositories import intelligence as repo
from schemas.incidents import ReviewInSchema, ReviewOutSchema
from services import review_service
from flask import g
from schemas.ingestion import EventDetailSchema, EventListSchema, EventQuerySchema
from security.rbac import require_permission

bp = Blueprint("events", __name__, url_prefix="/api/v1/events", description="AI event candidates (review queue)")


def _summary(s, e):
    src = repo.get_source(s, e.source_id)
    return {"id": e.id, "event_type": e.event_type, "status": e.status, "source_type": e.source_type,
            "source_name": src.name if src else "?", "score": e.score, "started_at": e.started_at,
            "evidence_complete": e.evidence_complete, "is_manual": e.is_manual}


@bp.route("")
@require_permission("events.view")
@bp.arguments(EventQuerySchema, location="query")
@bp.response(200, EventListSchema)
def list_events(q):
    s = get_session()
    rows, total = repo.list_events(s, status=q["status"], source_type=q["source_type"],
                                   limit=q["limit"], offset=q["offset"])
    return {"items": [_summary(s, e) for e in rows], "total": total, "limit": q["limit"], "offset": q["offset"]}


@bp.route("/<uuid:event_id>")
@require_permission("events.view")
@bp.response(200, EventDetailSchema)
def get_event(event_id: uuid.UUID):
    """Candidate detail with full provenance: run, model (weights hash), source and source type."""
    s = get_session()
    e = repo.get_event(s, event_id)
    if e is None:
        raise ApiError(404, "not_found", "Event not found")
    run, model, src = repo.get_run(s, e.run_id), repo.get_model(s, e.model_id), repo.get_source(s, e.source_id)
    out = _summary(s, e)
    out.update({
        "ended_at": e.ended_at, "zone_id": e.zone_id, "reasoning": e.reasoning, "track_refs": e.track_refs,
        "received_at": e.received_at, "schema_version": e.schema_version,
        "run": {"id": str(run.id), "started_at": run.started_at.isoformat(), "status": run.status,
                "source_type": run.source_type},
        "model": {"id": str(model.id), "name": model.name, "version": model.version,
                  "weights_sha256": model.weights_sha256},
        "source": {"id": str(src.id), "name": src.name, "source_type": src.source_type},
        "evidence": [{"id": a.id, "kind": a.kind, "sha256": a.sha256, "size_bytes": a.size_bytes,
                      "captured_at": a.captured_at} for a in repo.evidence_for_event(s, e.id)],
    })
    return out


@bp.route("/<uuid:event_id>/review", methods=["POST"])
@require_permission("events.review")
@bp.arguments(ReviewInSchema)
@bp.response(200, ReviewOutSchema)
def review_event(body, event_id: uuid.UUID):
    """Human decision on a candidate. Accepting creates/correlates an incident (INV-02/03); reason is mandatory."""
    return review_service.decide(get_session(), event_id, g.user.id, body["decision"], body["reason"])
