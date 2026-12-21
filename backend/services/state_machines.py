"""One state machine per entity (INV-08). The backend alone decides which transitions are legal.
[PROPOSED] - see ADR-192."""
from middleware.errors import ApiError

EVENT_TRANSITIONS = {
    "pending_review": {"accepted", "rejected", "needs_more_evidence"},
    "needs_more_evidence": {"accepted", "rejected"},
    "accepted": set(),
    "rejected": set(),
}

INCIDENT_TRANSITIONS = {
    "open": {"in_progress", "closed_invalid"},
    "reopened": {"in_progress", "closed_invalid"},
    "in_progress": {"cleanup_submitted", "closed_invalid"},
    "cleanup_submitted": {"resolved", "reopened"},   # resolved only with a verification record (INV-05, DB trigger)
    "resolved": {"reopened"},
    "closed_invalid": set(),
}

CASE_TRANSITIONS = {
    "created": {"assigned"},
    "assigned": {"cleanup_submitted"},
    "cleanup_submitted": {"verified", "rejected_cleanup"},
    "rejected_cleanup": {"reassigned"},
    "reassigned": {"cleanup_submitted"},
    "verified": set(),
}


def check(table: dict, entity: str, current: str, target: str) -> None:
    if target not in table.get(current, set()):
        raise ApiError(409, "invalid_transition", f"{entity}: cannot move from '{current}' to '{target}'",
                       {"from": current, "to": target, "allowed": sorted(table.get(current, set()))})
