"""Anonymous public API. No session, no cookies, so CSRF does not apply; protected by rate limits instead.
Responses use ONLY services/public_projection.py (INV-10)."""
from flask import current_app, jsonify, request
from flask_smorest import Blueprint

from database.session import get_session
from extensions import limiter
from middleware.errors import ApiError
from models import CitizenReport
from services import public_projection, report_service
from sqlalchemy import select

bp = Blueprint("public", __name__, url_prefix="/api/v1/public", description="Anonymous public API (restricted projection)")


def _float(name):
    try:
        return float(request.form[name])
    except (KeyError, ValueError):
        raise ApiError(400, "validation_error", f"'{name}' is required and must be a number")


@bp.route("/reports", methods=["POST"])
@limiter.limit(lambda: current_app.config["REPORT_RATE_LIMIT"])
def submit_report():
    """multipart/form-data: lat, lon, description (<=1000 chars), contact (optional, never published), photos (<=3)."""
    description = (request.form.get("description") or "").strip() or None
    contact = (request.form.get("contact") or "").strip() or None
    if description and len(description) > 1000:
        raise ApiError(400, "validation_error", "Description is too long (max 1000 characters)")
    if contact and len(contact) > 200:
        raise ApiError(400, "validation_error", "Contact is too long")
    photos = [f.read(10 * 1024 * 1024 + 1) for f in request.files.getlist("photos")]
    r = report_service.submit(get_session(), lat=_float("lat"), lon=_float("lon"), description=description,
                              contact=contact, photos=photos)
    return jsonify({"tracking_code": r.tracking_code,
                    "message": "Report received. Keep this code to follow its progress."}), 201


@bp.route("/reports/<string:code>")
@limiter.limit(lambda: current_app.config["TRACKING_RATE_LIMIT"])
def track(code: str):
    s = get_session()
    r = s.scalars(select(CitizenReport).where(CitizenReport.tracking_code == report_service.normalise_code(code))).first()
    if r is None:
        raise ApiError(404, "not_found", "No report found for this code")
    return jsonify(public_projection.tracking_view(s, r))


@bp.route("/hotspots")
def hotspots():
    return jsonify(public_projection.hotspots(get_session()))


@bp.route("/stats")
def stats():
    return jsonify(public_projection.stats(get_session()))
