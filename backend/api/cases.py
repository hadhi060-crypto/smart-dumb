import uuid

from flask import g, request
from flask_smorest import Blueprint
from sqlalchemy import func, select

from database.session import get_session
from middleware.errors import ApiError
from models import (Assignment, CleanupEvidence, CleanupSubmission, MunicipalCase, Role, User, UserRole,
                    VerificationRecord)
from repositories import identity as identity_repo
from schemas.cases import (AssigneeSchema, AssignInSchema, CaseDetailSchema, CaseListSchema, CaseQuerySchema,
                           CaseSchema, VerifyInSchema)
from security.rbac import require_permission
from services import case_service

bp = Blueprint("cases", __name__, url_prefix="/api/v1", description="Municipal cases, cleanup and verification")


def _case_out(s, c: MunicipalCase) -> dict:
    a = s.scalars(select(Assignment).where(Assignment.case_id == c.id)
                  .order_by(Assignment.status != "active", Assignment.created_at.desc())).first()
    u = s.get(User, a.assigned_to) if a else None
    return {"id": c.id, "incident_id": c.incident_id, "status": c.status, "created_at": c.created_at,
            "assigned_to": a.assigned_to if a else None, "assigned_to_name": u.display_name if u else None,
            "due_at": a.due_at if a else None}


def _person(s, uid):
    u = s.get(User, uid)
    return {"id": str(uid), "name": u.display_name if u else None}


@bp.route("/incidents/<uuid:incident_id>/cases", methods=["POST"])
@require_permission("cases.manage")
@bp.response(201, CaseSchema)
def create_case(incident_id: uuid.UUID):
    """Explicit officer action: an incident is not a case (INV-04)."""
    s = get_session()
    return _case_out(s, case_service.create_case(s, g.user.id, incident_id))


@bp.route("/cases")
@require_permission("incidents.view")
@bp.arguments(CaseQuerySchema, location="query")
@bp.response(200, CaseListSchema)
def list_cases(q):
    s = get_session()
    stmt = select(MunicipalCase)
    if q["status"]:
        stmt = stmt.where(MunicipalCase.status == q["status"])
    if q["mine"]:
        stmt = stmt.where(MunicipalCase.id.in_(select(Assignment.case_id).where(
            Assignment.assigned_to == g.user.id, Assignment.status == "active")))
    total = s.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = s.scalars(stmt.order_by(MunicipalCase.created_at.desc()).limit(q["limit"]).offset(q["offset"])).all()
    return {"items": [_case_out(s, c) for c in rows], "total": total}


@bp.route("/cases/assignees")
@require_permission("cases.assign")
@bp.response(200, AssigneeSchema(many=True))
def assignees():
    s = get_session()
    ids = [u.id for u in s.scalars(select(User).where(User.is_active.is_(True)))
           if "cases.submit_cleanup" in identity_repo.permission_codes_for(s, u.id)]
    return [{"id": u.id, "display_name": u.display_name} for u in s.scalars(select(User).where(User.id.in_(ids)))]


@bp.route("/cases/<uuid:case_id>")
@require_permission("incidents.view")
@bp.response(200, CaseDetailSchema)
def get_case(case_id: uuid.UUID):
    s = get_session()
    c = s.get(MunicipalCase, case_id)
    if c is None:
        raise ApiError(404, "not_found", "Case not found")
    out = _case_out(s, c)
    subs = s.scalars(select(CleanupSubmission).where(CleanupSubmission.case_id == c.id)
                     .order_by(CleanupSubmission.submitted_at)).all()
    out["submissions"] = [{"id": str(x.id), "submitted_by": _person(s, x.submitted_by), "notes": x.notes,
                           "submitted_at": x.submitted_at.isoformat(),
                           "photo_asset_ids": [str(e.asset_id) for e in s.scalars(
                               select(CleanupEvidence).where(CleanupEvidence.submission_id == x.id))]} for x in subs]
    out["verifications"] = [{"id": str(v.id), "submission_id": str(v.submission_id), "outcome": v.outcome,
                             "verified_by": _person(s, v.verified_by), "notes": v.notes,
                             "verified_at": v.verified_at.isoformat()}
                            for v in s.scalars(select(VerificationRecord).where(
                                VerificationRecord.submission_id.in_([x.id for x in subs] or [uuid.uuid4()])))]
    return out


@bp.route("/cases/<uuid:case_id>/assign", methods=["POST"])
@require_permission("cases.assign")
@bp.arguments(AssignInSchema)
@bp.response(200, CaseSchema)
def assign_case(body, case_id: uuid.UUID):
    s = get_session()
    case_service.assign(s, g.user.id, case_id, body["assignee_id"], body["due_at"])
    return _case_out(s, s.get(MunicipalCase, case_id))


@bp.route("/cases/<uuid:case_id>/cleanup", methods=["POST"])
@require_permission("cases.submit_cleanup")
@bp.response(201, CaseSchema)
def submit_cleanup(case_id: uuid.UUID):
    """multipart/form-data: `photos` (1-5 JPEG/PNG, validated by magic bytes) and optional `notes`."""
    photos = [f.read(10 * 1024 * 1024 + 1) for f in request.files.getlist("photos")]
    s = get_session()
    case_service.submit_cleanup(s, g.user.id, case_id, (request.form.get("notes") or None), photos)
    return _case_out(s, s.get(MunicipalCase, case_id))


@bp.route("/cases/<uuid:case_id>/verify", methods=["POST"])
@require_permission("cases.verify")
@bp.arguments(VerifyInSchema)
@bp.response(200, CaseSchema)
def verify_case(body, case_id: uuid.UUID):
    s = get_session()
    case_service.verify(s, g.user.id, case_id, body["outcome"], body["notes"])
    return _case_out(s, s.get(MunicipalCase, case_id))
