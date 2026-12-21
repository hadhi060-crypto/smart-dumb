import uuid

from flask import g
from flask_smorest import Blueprint
from sqlalchemy import func, select

from database.session import get_session
from middleware.errors import ApiError
from models import (AiEvent, AiModel, CitizenReport, Incident, IncidentEvent, IncidentHistory, IncidentReport,
                    MunicipalCase)
from schemas.incidents import (IncidentDetailSchema, IncidentListSchema, IncidentQuerySchema, IncidentSchema,
                               IncidentStatusInSchema)
from security.rbac import require_permission
from services import incident_service
from services.incident_service import is_test_event

bp = Blueprint("incidents", __name__, url_prefix="/api/v1/incidents", description="Incidents (staff view)")


def summarise(s, inc: Incident) -> dict:
    evs = s.scalars(select(AiEvent).join(IncidentEvent, IncidentEvent.event_id == AiEvent.id)
                    .where(IncidentEvent.incident_id == inc.id)).all()
    lat = lon = None
    if inc.geom is not None:
        lon, lat = s.execute(select(func.ST_X(inc.geom), func.ST_Y(inc.geom))).one()
    return {"id": inc.id, "title": inc.title, "status": inc.status, "priority": inc.priority,
            "zone_id": inc.zone_id, "location_id": inc.location_id, "lat": lat, "lon": lon,
            "first_event_at": inc.first_event_at, "last_event_at": inc.last_event_at,
            "source_types": sorted({e.source_type for e in evs}),
            "has_test_data": any(is_test_event(s, e) for e in evs), "event_count": len(evs),
            "created_at": inc.created_at}, evs


@bp.route("")
@require_permission("incidents.view")
@bp.arguments(IncidentQuerySchema, location="query")
@bp.response(200, IncidentListSchema)
def list_incidents(q):
    s = get_session()
    stmt = select(Incident)
    if q["status"]:
        stmt = stmt.where(Incident.status == q["status"])
    total = s.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = s.scalars(stmt.order_by(Incident.created_at.desc()).limit(q["limit"]).offset(q["offset"])).all()
    return {"items": [summarise(s, i)[0] for i in rows], "total": total, "limit": q["limit"], "offset": q["offset"]}


@bp.route("/<uuid:incident_id>")
@require_permission("incidents.view")
@bp.response(200, IncidentDetailSchema)
def get_incident(incident_id: uuid.UUID):
    s = get_session()
    inc = s.get(Incident, incident_id)
    if inc is None:
        raise ApiError(404, "not_found", "Incident not found")
    out, evs = summarise(s, inc)
    out["events"] = [{"id": str(e.id), "event_type": e.event_type, "status": e.status, "source_type": e.source_type,
                      "score": e.score, "started_at": e.started_at.isoformat(),
                      "is_test_data": is_test_event(s, e), "is_manual": e.is_manual} for e in evs]
    out["history"] = [{"from": h.from_status, "to": h.to_status, "actor_id": str(h.actor_id) if h.actor_id else None,
                       "reason": h.reason, "at": h.created_at.isoformat()}
                      for h in s.scalars(select(IncidentHistory).where(IncidentHistory.incident_id == inc.id)
                                         .order_by(IncidentHistory.created_at))]
    out["cases"] = [{"id": str(c.id), "status": c.status} for c in
                    s.scalars(select(MunicipalCase).where(MunicipalCase.incident_id == inc.id))]
    out["reports"] = [{"id": str(r.id), "status": r.status} for r in
                      s.scalars(select(CitizenReport).join(IncidentReport, IncidentReport.report_id == CitizenReport.id)
                                .where(IncidentReport.incident_id == inc.id))]
    return out


@bp.route("/<uuid:incident_id>/status", methods=["POST"])
@require_permission("incidents.manage")
@bp.arguments(IncidentStatusInSchema)
@bp.response(200, IncidentSchema)
def set_status(body, incident_id: uuid.UUID):
    """Manual status change. `resolved` is refused here: it is reached only through a verification record (INV-05)."""
    if body["status"] == "resolved":
        raise ApiError(409, "resolution_requires_verification",
                       "An incident becomes resolved only through an independent verification record")
    s = get_session()
    inc = s.get(Incident, incident_id)
    if inc is None:
        raise ApiError(404, "not_found", "Incident not found")
    try:
        incident_service.change_status(s, inc, body["status"], g.user.id, body["reason"])
        s.commit()
    except Exception:
        s.rollback()
        raise
    return summarise(s, inc)[0]
