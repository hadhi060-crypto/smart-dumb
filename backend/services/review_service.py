"""Human review decisions on AI event candidates (INV-02/03). The decision, its reason, the resulting incident,
the incident history and the audit rows are written in ONE transaction (INV-14)."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from middleware.errors import ApiError
from models import AiEvent, EventReview
from models.enums import REVIEW_DECISIONS
from services import audit, incident_service, state_machines


def decide(s: Session, event_id: uuid.UUID, reviewer_id: uuid.UUID, decision: str, reason: str) -> dict:
    if decision not in REVIEW_DECISIONS:
        raise ApiError(400, "validation_error", "Unknown decision", {"allowed": list(REVIEW_DECISIONS)})
    reason = (reason or "").strip()
    if not reason:
        raise ApiError(400, "validation_error", "A reason is required for every review decision")
    e = s.scalar(select(AiEvent).where(AiEvent.id == event_id).with_for_update())
    if e is None:
        raise ApiError(404, "not_found", "Event not found")
    try:
        state_machines.check(state_machines.EVENT_TRANSITIONS, "event", e.status, decision)
        prev = e.status
        e.status = decision
        review = EventReview(event_id=e.id, reviewer_id=reviewer_id, decision=decision, reason=reason)
        s.add(review)
        s.flush()
        incident = created = None
        if decision == "accepted":
            incident, created = incident_service.create_or_correlate(s, e, reviewer_id, reason)
        audit.record(s, action=f"event.review.{decision}", classification="review", actor_id=reviewer_id,
                     entity_type="ai_event", entity_id=e.id,
                     details={"from": prev, "to": decision, "reason": reason, "review_id": str(review.id),
                              "incident_id": str(incident.id) if incident else None,
                              "incident_created": created})
        s.commit()
    except Exception:
        s.rollback()
        raise
    return {"event_id": e.id, "status": e.status, "review_id": review.id,
            "incident_id": incident.id if incident else None, "incident_created": created}
