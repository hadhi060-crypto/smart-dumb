import uuid

from flask import g
from flask_smorest import Blueprint
import marshmallow as ma
from marshmallow import fields as f, validate
from sqlalchemy import func, select

from database.session import get_session
from middleware.errors import ApiError
from models import CitizenReport, IncidentReport, ReportEvidence
from security.rbac import require_permission
from services import report_service

bp = Blueprint("reports", __name__, url_prefix="/api/v1/reports", description="Citizen reports (staff view)")


class ReasonIn(ma.Schema):
    reason = f.String(required=True, validate=validate.Length(min=3, max=2000))


class LinkIn(ma.Schema):
    incident_id = f.UUID(required=True)


def _out(s, r: CitizenReport):
    lon, lat = s.execute(select(func.ST_X(r.geom), func.ST_Y(r.geom))).one()
    return {"id": str(r.id), "tracking_code": r.tracking_code, "status": r.status, "description": r.description,
            "reporter_contact": r.reporter_contact, "lat": lat, "lon": lon, "created_at": r.created_at.isoformat(),
            "merged_into_id": str(r.merged_into_id) if r.merged_into_id else None,
            "incident_ids": [str(x) for x in s.scalars(select(IncidentReport.incident_id).where(IncidentReport.report_id == r.id))],
            "photo_asset_ids": [str(x) for x in s.scalars(select(ReportEvidence.asset_id).where(ReportEvidence.report_id == r.id))]}


@bp.route("")
@require_permission("reports.manage")
def list_reports():
    s = get_session()
    rows = s.scalars(select(CitizenReport).order_by(CitizenReport.created_at.desc()).limit(200)).all()
    return {"items": [_out(s, r) for r in rows]}


@bp.route("/<uuid:report_id>")
@require_permission("reports.manage")
def get_report(report_id: uuid.UUID):
    s = get_session()
    r = s.get(CitizenReport, report_id)
    if r is None:
        raise ApiError(404, "not_found", "Report not found")
    return _out(s, r)


@bp.route("/<uuid:report_id>/link", methods=["POST"])
@require_permission("reports.manage")
@bp.arguments(LinkIn)
def link(body, report_id: uuid.UUID):
    s = get_session()
    return _out(s, report_service.link_to_incident(s, g.user.id, report_id, body["incident_id"]))


@bp.route("/<uuid:report_id>/create-incident", methods=["POST"])
@require_permission("incidents.manage")
@bp.arguments(ReasonIn)
def create_incident(body, report_id: uuid.UUID):
    s = get_session()
    inc = report_service.create_incident_from_report(s, g.user.id, report_id, body["reason"])
    return {"incident_id": str(inc.id)}, 201


@bp.route("/<uuid:report_id>/reject", methods=["POST"])
@require_permission("reports.manage")
@bp.arguments(ReasonIn)
def reject(body, report_id: uuid.UUID):
    s = get_session()
    return _out(s, report_service.reject(s, g.user.id, report_id, body["reason"]))
