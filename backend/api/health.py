from flask_smorest import Blueprint
from sqlalchemy import text

from database.session import get_session
from middleware.errors import ApiError
from schemas.common import ErrorEnvelopeSchema, HealthSchema

bp = Blueprint("health", __name__, url_prefix="/api/v1", description="Service health")


@bp.route("/health")
@bp.response(200, HealthSchema)
@bp.alt_response(503, schema=ErrorEnvelopeSchema, description="Database unreachable")
def health():
    """200 when the API and the database are up; 503 when the database is down."""
    try:
        get_session().execute(text("SELECT 1"))
    except Exception:
        raise ApiError(503, "database_unavailable", "Database is unreachable")
    return {"status": "ok", "database": "ok", "version": "v1"}
