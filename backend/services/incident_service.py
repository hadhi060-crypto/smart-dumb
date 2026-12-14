"""Incident creation, correlation and status changes. An incident is NOT an AI event (INV-03) and NOT a municipal
case (INV-04): it is created only here, by the backend, after a human acceptance."""
import datetime
import uuid

from geoalchemy2 import Geography
from sqlalchemy import cast, func, or_, select
from sqlalchemy.orm import Session

from models import AiEvent, Incident, IncidentEvent, IncidentHistory, MonitoringZone, VideoSource
from models.monitoring import Camera, Location
from services import audit, state_machines

CORRELATION_RADIUS_M = 50       # [PROPOSED] ADR-192
CORRELATION_WINDOW_H = 24       # [PROPOSED] ADR-192
CLOSED = ("resolved", "closed_invalid")
PRIORITY_BY_TYPE = {"suspected_dumping": 2, "accumulation": 2, "unattended_waste": 3, "removal_observed": 4}


def event_location(s: Session, e: AiEvent):
    """(location_id, geom) of an event: via its zone, else via its source's camera. Either may be None."""
    loc_id = None
    if e.zone_id:
        z = s.get(MonitoringZone, e.zone_id)
        loc_id = z.location_id if z else None
    if loc_id is None:
        src = s.get(VideoSource, e.source_id)
        if src and src.camera_id:
            cam = s.get(Camera, src.camera_id)
            loc_id = cam.location_id if cam else None
    if loc_id is None:
        return None, None
    return loc_id, s.get(Location, loc_id).geom


def find_open_incident(s: Session, e: AiEvent, location_id, zone_id) -> Incident | None:
    """Same zone OR within 50 m, and within 24 h, of a not-closed incident."""
    window = datetime.timedelta(hours=CORRELATION_WINDOW_H)
    q = select(Incident).where(Incident.status.not_in(CLOSED),
                               Incident.last_event_at >= e.started_at - window,
                               Incident.first_event_at <= e.started_at + window)
    clauses = []
    if zone_id is not None:
        clauses.append(Incident.zone_id == zone_id)
    if location_id is not None:
        lon, lat = s.execute(select(func.ST_X(Location.geom), func.ST_Y(Location.geom))
                             .where(Location.id == location_id)).one()
        here = cast(func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326), Geography)
        clauses.append(func.ST_DWithin(cast(Incident.geom, Geography), here, CORRELATION_RADIUS_M))
    if not clauses:
        return None
    return s.scalars(q.where(or_(*clauses)).order_by(Incident.created_at)).first()


def add_history(s: Session, incident_id, from_status, to_status, actor_id, reason):
    s.add(IncidentHistory(incident_id=incident_id, from_status=from_status, to_status=to_status,
                          actor_id=actor_id, reason=reason))


def create_or_correlate(s: Session, e: AiEvent, actor_id: uuid.UUID, reason: str) -> tuple[Incident, bool]:
    """Called from the review service in the review transaction. Returns (incident, created)."""
    location_id, geom = event_location(s, e)
    inc = find_open_incident(s, e, location_id, e.zone_id)
    created = inc is None
    if created:
        inc = Incident(title=f"{e.event_type.replace('_', ' ').capitalize()} ({e.source_type})", status="open",
                       location_id=location_id, zone_id=e.zone_id, geom=geom,
                       priority=PRIORITY_BY_TYPE.get(e.event_type, 3),
                       first_event_at=e.started_at, last_event_at=e.ended_at or e.started_at)
        s.add(inc)
        s.flush()
        add_history(s, inc.id, None, "open", actor_id, f"Created from accepted AI event {e.id}: {reason}")
    else:
        inc.first_event_at = min(inc.first_event_at, e.started_at)
        inc.last_event_at = max(inc.last_event_at, e.ended_at or e.started_at)
        add_history(s, inc.id, inc.status, inc.status, actor_id, f"Correlated AI event {e.id}: {reason}")
    s.add(IncidentEvent(incident_id=inc.id, event_id=e.id))
    return inc, created


def change_status(s: Session, inc: Incident, target: str, actor_id: uuid.UUID, reason: str,
                  *, audit_action: str = "incident.status_changed") -> None:
    """The ONLY way an incident status changes. Caller commits."""
    state_machines.check(state_machines.INCIDENT_TRANSITIONS, "incident", inc.status, target)
    prev = inc.status
    inc.status = target
    add_history(s, inc.id, prev, target, actor_id, reason)
    audit.record(s, action=audit_action, classification="incident", actor_id=actor_id, entity_type="incident",
                 entity_id=inc.id, details={"from": prev, "to": target, "reason": reason})


def is_test_event(s: Session, e: AiEvent) -> bool:
    """INV-12 / honesty: simulated sources and the MOCK-CLIENT model are always flagged as test data."""
    from models import AiModel
    m = s.get(AiModel, e.model_id)
    return e.source_type == "simulation" or bool(m and m.name == "MOCK-CLIENT")
