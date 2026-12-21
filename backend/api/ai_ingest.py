import copy
import json

from flask import g, request
from flask_smorest import Blueprint

from database.session import get_session
from integrations import contracts
from middleware.errors import ApiError
from schemas.common import ErrorEnvelopeSchema
from schemas.ingestion import (AckSchema, HealthPostSchema, ModelAckSchema, ModelRegisterSchema,
                               RunFinishSchema, RunRegisterSchema)
from security.hmac_auth import require_ai_signature
from services import ingestion_service as svc

bp = Blueprint("ai_ingest", __name__, url_prefix="/api/v1/ai",
               description="AI engine ingestion. HMAC-signed (X-Client-Id, X-Timestamp, X-Signature). "
                           "This identity can reach only these endpoints (INV-07).")


def _event_request_body() -> dict:
    """OpenAPI request body generated from the JSON Schema in /contracts (single source of truth)."""
    ev = copy.deepcopy(contracts._load("ai_event"))
    meta = contracts._load("evidence_metadata")
    for d in (ev, meta):
        d.pop("$schema", None), d.pop("$id", None)
    ev["properties"]["evidence"]["items"] = meta
    return {"required": True, "content": {"application/json": {"schema": ev}}}


@bp.route("/models", methods=["POST"])
@require_ai_signature("ai.ingest")
@bp.arguments(ModelRegisterSchema)
@bp.response(201, ModelAckSchema)
def register_model(data):
    """Register model weights (idempotent on name+version+weights hash)."""
    m, created = svc.register_model(get_session(), g.ai_client_id, data)
    return ({"id": m.id, "created": created}, 201 if created else 200)


@bp.route("/runs", methods=["POST"])
@require_ai_signature("ai.ingest")
@bp.arguments(RunRegisterSchema)
@bp.response(201, AckSchema)
def register_run(data):
    """Register a processing run. source_type must equal the registered source's type (INV-12)."""
    run, created = svc.register_run(get_session(), g.ai_client_id, data)
    return ({"id": run.id, "created": created, "status": run.status}, 201 if created else 200)


@bp.route("/runs/<uuid:run_id>/finish", methods=["POST"])
@require_ai_signature("ai.ingest")
@bp.arguments(RunFinishSchema)
@bp.response(200, AckSchema)
def finish_run(data, run_id):
    run = svc.finish_run(get_session(), g.ai_client_id, run_id, data)
    return {"id": run.id, "created": False, "status": run.status}


@bp.route("/events", methods=["POST"])
@require_ai_signature("ai.ingest")
@bp.doc(requestBody=_event_request_body())
@bp.response(201, AckSchema)
@bp.alt_response(200, schema=AckSchema, description="Replay of a known idempotency_key: the original result is returned")
@bp.alt_response(422, schema=ErrorEnvelopeSchema, description="Contract violation or unknown reference")
def ingest_event():
    """Ingest one AI event. Saved as `pending_review`. Idempotent on `idempotency_key`."""
    try:
        payload = json.loads(request.get_data() or b"null")
    except json.JSONDecodeError:
        raise ApiError(400, "invalid_json", "Body is not valid JSON")
    ev, created = svc.ingest_event(get_session(), g.ai_client_id, payload)
    return ({"id": ev.id, "created": created, "status": ev.status}, 201 if created else 200)


@bp.route("/health", methods=["POST"])
@require_ai_signature("ai.health")
@bp.arguments(HealthPostSchema)
@bp.response(204)
def post_health(data):
    """Heartbeat / gap report from the AI engine (INV-11: gaps are recorded, not hidden)."""
    svc.record_health(get_session(), g.ai_client_id, data)
