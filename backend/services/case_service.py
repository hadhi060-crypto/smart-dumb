"""Municipal cases, assignment, cleanup submission and independent verification.

INV-04  a case is a separate record; creating one is an explicit action by an officer.
INV-05  an incident reaches `resolved` only after a verification record (service order + DB trigger).
INV-15  the verifier is not the cleanup submitter (service check here + DB CHECK/composite FK).
Every public function commits (or rolls back) its own single transaction and writes audit rows inside it (INV-14).
"""
import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from middleware.errors import ApiError
from models import (Assignment, CleanupEvidence, CleanupSubmission, Incident, MunicipalCase, User,
                    VerificationRecord)
from services import audit, incident_service, rbac_service, state_machines, upload_service
from repositories import identity as identity_repo

ACTIVE_CASE = ("created", "assigned", "cleanup_submitted", "rejected_cleanup", "reassigned")


def _case(s: Session, case_id: uuid.UUID) -> MunicipalCase:
    c = s.scalar(select(MunicipalCase).where(MunicipalCase.id == case_id).with_for_update())
    if c is None:
        raise ApiError(404, "not_found", "Case not found")
    return c


def _tx(s: Session, fn):
    try:
        out = fn()
        s.commit()
        return out
    except Exception:
        s.rollback()
        raise


def active_assignment(s: Session, case_id) -> Assignment | None:
    return s.scalars(select(Assignment).where(Assignment.case_id == case_id, Assignment.status == "active")).first()


def create_case(s: Session, actor_id: uuid.UUID, incident_id: uuid.UUID) -> MunicipalCase:
    def work():
        inc = s.scalar(select(Incident).where(Incident.id == incident_id).with_for_update())
        if inc is None:
            raise ApiError(404, "not_found", "Incident not found")
        if inc.status not in ("open", "reopened"):
            raise ApiError(409, "incident_not_actionable", f"Cannot open a case for an incident that is '{inc.status}'")
        if s.scalars(select(MunicipalCase).where(MunicipalCase.incident_id == inc.id,
                                                 MunicipalCase.status.in_(ACTIVE_CASE))).first():
            raise ApiError(409, "case_exists", "This incident already has an active case")
        c = MunicipalCase(incident_id=inc.id, status="created", created_by=actor_id)
        s.add(c)
        s.flush()
        audit.record(s, action="case.created", classification="operations", actor_id=actor_id, entity_type="case",
                     entity_id=c.id, details={"incident_id": str(inc.id)})
        return c
    return _tx(s, work)


def assign(s: Session, actor_id: uuid.UUID, case_id: uuid.UUID, assignee_id: uuid.UUID,
           due_at: datetime.datetime | None = None) -> Assignment:
    def work():
        c = _case(s, case_id)
        target = "reassigned" if c.status == "rejected_cleanup" else "assigned"
        state_machines.check(state_machines.CASE_TRANSITIONS, "case", c.status, target)
        user = s.get(User, assignee_id)
        if user is None or not user.is_active:
            raise ApiError(422, "invalid_assignee", "Assignee must be an active user")
        if "cases.submit_cleanup" not in identity_repo.permission_codes_for(s, user.id):
            raise ApiError(422, "invalid_assignee", "Assignee cannot perform cleanup work")
        for old in s.scalars(select(Assignment).where(Assignment.case_id == c.id, Assignment.status == "active")):
            old.status = "cancelled"
        a = Assignment(case_id=c.id, assigned_to=assignee_id, assigned_by=actor_id, status="active", due_at=due_at)
        s.add(a)
        prev, c.status = c.status, target
        inc = s.get(Incident, c.incident_id)
        if inc.status in ("open", "reopened"):
            incident_service.change_status(s, inc, "in_progress", actor_id, f"Case {c.id} {target}",
                                           audit_action="incident.status_changed")
        s.flush()
        audit.record(s, action=f"case.{target}", classification="operations", actor_id=actor_id, entity_type="case",
                     entity_id=c.id, details={"from": prev, "to": target, "assigned_to": str(assignee_id),
                                              "assignment_id": str(a.id)})
        return a
    return _tx(s, work)


def submit_cleanup(s: Session, actor_id: uuid.UUID, case_id: uuid.UUID, notes: str | None,
                   photos: list[bytes]) -> CleanupSubmission:
    """A SUBMISSION is a claim; the incident only moves to `cleanup_submitted`, never to `resolved` (INV-05)."""
    if not photos:
        raise ApiError(400, "photo_required", "At least one cleanup photo is required")
    if len(photos) > 5:
        raise ApiError(400, "too_many_photos", "At most 5 photos per submission")
    written = []

    def work():
        c = _case(s, case_id)
        state_machines.check(state_machines.CASE_TRANSITIONS, "case", c.status, "cleanup_submitted")
        a = active_assignment(s, c.id)
        if a is None or a.assigned_to != actor_id:
            raise ApiError(403, "not_assignee", "Only the assigned officer can submit cleanup for this case")
        sub = CleanupSubmission(case_id=c.id, assignment_id=a.id, submitted_by=actor_id, notes=notes)
        s.add(sub)
        s.flush()
        for data in photos:
            asset = upload_service.store_image(s, data, kind="cleanup_photo", subdir="cleanup")
            written.append(asset)
            s.add(CleanupEvidence(submission_id=sub.id, asset_id=asset.id))
        prev, c.status = c.status, "cleanup_submitted"
        a.status = "completed"
        inc = s.get(Incident, c.incident_id)
        incident_service.change_status(s, inc, "cleanup_submitted", actor_id, "Cleanup submitted - awaiting verification")
        audit.record(s, action="case.cleanup_submitted", classification="operations", actor_id=actor_id,
                     entity_type="case", entity_id=c.id,
                     details={"from": prev, "submission_id": str(sub.id), "photos": len(photos)})
        return sub
    try:
        return _tx(s, work)
    except Exception:
        upload_service.discard_files(written)
        raise


def verify(s: Session, verifier_id: uuid.UUID, case_id: uuid.UUID, outcome: str, notes: str | None) -> VerificationRecord:
    if outcome not in ("verified", "rejected"):
        raise ApiError(400, "validation_error", "outcome must be 'verified' or 'rejected'")
    if outcome == "rejected" and not (notes or "").strip():
        raise ApiError(400, "validation_error", "Notes are required when rejecting a cleanup")

    def work():
        c = _case(s, case_id)
        target = "verified" if outcome == "verified" else "rejected_cleanup"
        state_machines.check(state_machines.CASE_TRANSITIONS, "case", c.status, target)
        sub = s.scalars(select(CleanupSubmission).where(CleanupSubmission.case_id == c.id)
                        .order_by(CleanupSubmission.submitted_at.desc())).first()
        if sub is None:
            raise ApiError(409, "no_submission", "There is no cleanup submission to verify")
        if sub.submitted_by == verifier_id:                                     # INV-15 service check
            audit.record(s, action="case.verification_denied_self", classification="security", actor_id=verifier_id,
                         entity_type="case", entity_id=c.id, details={"submission_id": str(sub.id)})
            s.commit()
            raise ApiError(403, "self_verification", "The verifier cannot be the person who submitted the cleanup")
        rec = VerificationRecord(submission_id=sub.id, submitted_by=sub.submitted_by, verified_by=verifier_id,
                                 outcome=outcome, notes=notes)
        s.add(rec)
        s.flush()                       # the verification record exists BEFORE any status becomes verified/resolved
        prev, c.status = c.status, target
        inc = s.get(Incident, c.incident_id)
        if outcome == "verified":
            incident_service.change_status(s, inc, "resolved", verifier_id, f"Verified cleanup (record {rec.id})",
                                           audit_action="incident.resolved")
        else:
            incident_service.change_status(s, inc, "reopened", verifier_id, f"Cleanup rejected: {notes}",
                                           audit_action="incident.reopened")
        s.flush()
        audit.record(s, action=f"case.verification.{outcome}", classification="operations", actor_id=verifier_id,
                     entity_type="case", entity_id=c.id,
                     details={"from": prev, "to": target, "verification_id": str(rec.id),
                              "submission_id": str(sub.id), "notes": notes})
        return rec
    try:
        return _tx(s, work)
    except ApiError:
        raise
    except IntegrityError:
        raise ApiError(409, "verification_constraint", "Verification violates an integrity rule (INV-05/INV-15)")
