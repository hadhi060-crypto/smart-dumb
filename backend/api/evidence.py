import uuid

from flask import g, make_response, request, send_file
from flask_smorest import Blueprint

from database.session import get_session
from schemas.common import ErrorEnvelopeSchema
from security.rbac import require_permission
from services import evidence_service

bp = Blueprint("evidence", __name__, url_prefix="/api/v1/evidence",
               description="Evidence retrieval. The ONLY way to read an evidence file: authorised, hash-verified and audited.")


@bp.route("/<uuid:asset_id>")
@require_permission("evidence.view")
@bp.doc(responses={"200": {"description": "The evidence file (image/jpeg or video/mp4). Supports HTTP Range."}})
@bp.alt_response(401, schema=ErrorEnvelopeSchema, description="Not signed in")
@bp.alt_response(403, schema=ErrorEnvelopeSchema, description="Missing evidence.view")
@bp.alt_response(404, schema=ErrorEnvelopeSchema, description="Unknown asset or file missing from storage")
@bp.alt_response(409, schema=ErrorEnvelopeSchema, description="File does not match its recorded SHA-256 - NOT served")
def get_evidence(asset_id: uuid.UUID):
    """Stream one evidence file after verifying its SHA-256. One `evidence.accessed` audit row per viewing (not per Range chunk)."""
    rng = request.headers.get("Range", "")
    first_request = (not rng) or rng.replace(" ", "").startswith("bytes=0-")
    path, mime = evidence_service.open_verified(get_session(), asset_id, g.user.id, audit_access=first_request)
    resp = make_response(send_file(path, mimetype=mime, conditional=True, max_age=0, etag=False))
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Content-Disposition"] = "inline"
    return resp
