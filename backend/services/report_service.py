"""Anonymous citizen reports (no accounts, [PROPOSED] ADR-192) and their link to incidents.

A report is NOT an incident (INV-03/04 spirit): staff decide to link it to an incident or open one from it.
Duplicate merge: within 30 m and 48 h of an existing report -> merged; within 30 m of a live incident -> linked."""
import datetime
import secrets
import uuid

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from middleware.errors import ApiError
from models import CitizenReport, Incident, IncidentReport, ReportEvidence
from services import audit, incident_service, upload_service

MERGE_RADIUS_M = 30
MERGE_WINDOW_H = 48
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"        # no 0/O/1/I/L: readable when dictated
LIVE = ("open", "reopened", "in_progress", "cleanup_submitted")


def new_tracking_code() -> str:
    """100 bits of entropy (20 symbols from a 31-letter alphabet ~ 99 bits), non-sequential, unguessable."""
    raw = "".join(secrets.choice(ALPHABET) for _ in range(20))
    return "SD-" + "-".join(raw[i:i + 5] for i in range(0, 20, 5))


def normalise_code(code: str) -> str:
    return (code or "").strip().upper()


def _point(lat: float, lon: float):
    return func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)


def submit(s: Session, *, lat: float, lon: float, description: str | None, contact: str | None,
           photos: list[bytes], now: datetime.datetime | None = None) -> CitizenReport:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ApiError(400, "validation_error", "Location is out of range")
    if len(photos) > 3:
        raise ApiError(400, "too_many_photos", "At most 3 photos per report")
    now = now or datetime.datetime.now(datetime.timezone.utc)
    written = []
    try:
        pt = _point(lat, lon)
        window = datetime.timedelta(hours=MERGE_WINDOW_H)
        near = func.ST_DWithin(cast(CitizenReport.geom, Geography), cast(pt, Geography), MERGE_RADIUS_M)
        original = s.scalars(select(CitizenReport).where(
            CitizenReport.merged_into_id.is_(None), CitizenReport.status != "rejected",
            CitizenReport.created_at >= now - window, near).order_by(CitizenReport.created_at)).first()
        inc_near = s.scalars(select(Incident).where(
            Incident.status.in_(LIVE), Incident.geom.is_not(None),
            func.ST_DWithin(cast(Incident.geom, Geography), cast(pt, Geography), MERGE_RADIUS_M))
            .order_by(Incident.created_at)).first()
        r = CitizenReport(tracking_code=new_tracking_code(), description=description, reporter_contact=contact,
                          geom=pt, status="received")
        s.add(r)
        s.flush()
        outcome = "received"
        if original is not None:
            r.status, r.merged_into_id, outcome = "merged", original.id, "merged"
            for link in s.scalars(select(IncidentReport).where(IncidentReport.report_id == original.id)):
                s.add(IncidentReport(incident_id=link.incident_id, report_id=r.id))
        elif inc_near is not None:
            r.status, outcome = "linked", "linked"
            s.add(IncidentReport(incident_id=inc_near.id, report_id=r.id))
        for data in photos:
            a = upload_service.store_image(s, data, kind="report_photo", subdir="reports")
            written.append(a)
            s.add(ReportEvidence(report_id=r.id, asset_id=a.id))
        audit.record(s, action="report.submitted", classification="incident", actor_label="citizen:anonymous",
                     entity_type="citizen_report", entity_id=r.id,
                     details={"outcome": outcome, "photos": len(photos),
                              "merged_into": str(original.id) if original else None,
                              "linked_incident": str(inc_near.id) if (inc_near and not original) else None})
        s.commit()
        return r
    except Exception:
        s.rollback()
        upload_service.discard_files(written)
        raise


def _get_for_update(s: Session, report_id: uuid.UUID) -> CitizenReport:
    r = s.scalar(select(CitizenReport).where(CitizenReport.id == report_id).with_for_update())
    if r is None:
        raise ApiError(404, "not_found", "Report not found")
    return r


def link_to_incident(s: Session, actor_id, report_id, incident_id) -> CitizenReport:
    try:
        r = _get_for_update(s, report_id)
        inc = s.get(Incident, incident_id)
        if inc is None:
            raise ApiError(404, "not_found", "Incident not found")
        if r.status == "rejected":
            raise ApiError(409, "invalid_transition", "A rejected report cannot be linked")
        if s.get(IncidentReport, (incident_id, report_id)) is None:
            s.add(IncidentReport(incident_id=incident_id, report_id=report_id))
        if r.status == "received":
            r.status = "linked"
        audit.record(s, action="report.linked", classification="incident", actor_id=actor_id,
                     entity_type="citizen_report", entity_id=r.id, details={"incident_id": str(incident_id)})
        s.commit()
        return r
    except Exception:
        s.rollback()
        raise


def create_incident_from_report(s: Session, actor_id, report_id, reason: str) -> Incident:
    try:
        r = _get_for_update(s, report_id)
        if r.status not in ("received",):
            raise ApiError(409, "invalid_transition", f"Cannot open an incident from a '{r.status}' report")
        inc = Incident(title="Citizen-reported waste", status="open", geom=r.geom, priority=3,
                       first_event_at=r.created_at, last_event_at=r.created_at)
        s.add(inc)
        s.flush()
        incident_service.add_history(s, inc.id, None, "open", actor_id, f"Created from citizen report {r.id}: {reason}")
        s.add(IncidentReport(incident_id=inc.id, report_id=r.id))
        r.status = "linked"
        audit.record(s, action="report.incident_created", classification="incident", actor_id=actor_id,
                     entity_type="citizen_report", entity_id=r.id, details={"incident_id": str(inc.id), "reason": reason})
        s.commit()
        return inc
    except Exception:
        s.rollback()
        raise


def reject(s: Session, actor_id, report_id, reason: str) -> CitizenReport:
    try:
        r = _get_for_update(s, report_id)
        if r.status in ("rejected",):
            raise ApiError(409, "invalid_transition", "Already rejected")
        r.status = "rejected"
        audit.record(s, action="report.rejected", classification="incident", actor_id=actor_id,
                     entity_type="citizen_report", entity_id=r.id, details={"reason": reason})
        s.commit()
        return r
    except Exception:
        s.rollback()
        raise
