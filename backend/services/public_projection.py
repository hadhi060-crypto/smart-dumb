"""Public projection (INV-10). Everything the public site can see is built HERE from explicit whitelists.
Never exposed: reporter contacts, internal notes/reasons, audit data, user ids or names, evidence files or paths,
camera/source identity, raw coordinates of incidents (aggregated to a ~500 m grid), plates or people."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import AiEvent, CitizenReport, Incident, IncidentEvent, IncidentReport
from services.incident_service import is_test_event

GRID_DEG = 0.005   # ~550 m; [PROPOSED] ADR-192

PUBLIC_INCIDENT_STATUS = {
    "open": "reported", "reopened": "reported", "in_progress": "in_progress",
    "cleanup_submitted": "cleanup_awaiting_check", "resolved": "resolved",
}
PUBLIC_LABEL = {
    "received": "Report received", "merged": "Report received (combined with an earlier report nearby)",
    "linked": "Report linked to a known issue", "rejected": "Report reviewed - no action needed",
    "reported": "Issue confirmed and queued", "in_progress": "Cleanup in progress",
    "cleanup_awaiting_check": "Cleanup done - awaiting independent check", "resolved": "Resolved and verified",
}


def tracking_view(s: Session, report: CitizenReport) -> dict:
    status = {"received": "received", "merged": "merged", "rejected": "rejected"}.get(report.status)
    incident_status = None
    if report.status in ("linked", "merged"):
        inc = s.scalars(select(Incident).join(IncidentReport, IncidentReport.incident_id == Incident.id)
                        .where(IncidentReport.report_id == report.id).order_by(Incident.created_at)).first()
        if inc is not None and inc.status in PUBLIC_INCIDENT_STATUS:
            incident_status = PUBLIC_INCIDENT_STATUS[inc.status]
        status = status or "linked"
    headline = incident_status or status or "received"
    return {"tracking_code": report.tracking_code, "status": headline, "status_label": PUBLIC_LABEL[headline],
            "submitted_on": report.created_at.date().isoformat()}


def hotspots(s: Session) -> dict:
    cell = func.ST_SnapToGrid(Incident.geom, GRID_DEG)
    rows = s.execute(select(Incident.id, Incident.status, func.ST_X(cell), func.ST_Y(cell))
                     .where(Incident.geom.is_not(None), Incident.status.in_(list(PUBLIC_INCIDENT_STATUS)))).all()
    cells: dict[tuple[float, float], dict] = {}
    for inc_id, status, x, y in rows:
        c = cells.setdefault((x, y), {"lat": round(y, 4), "lon": round(x, 4), "total": 0,
                                      "by_status": {}, "includes_test_data": False})
        pub = PUBLIC_INCIDENT_STATUS[status]
        c["total"] += 1
        c["by_status"][pub] = c["by_status"].get(pub, 0) + 1
        evs = s.scalars(select(AiEvent).join(IncidentEvent, IncidentEvent.event_id == AiEvent.id)
                        .where(IncidentEvent.incident_id == inc_id)).all()
        if any(is_test_event(s, e) for e in evs):
            c["includes_test_data"] = True
    return {"cell_size_degrees": GRID_DEG, "cells": sorted(cells.values(), key=lambda c: (c["lat"], c["lon"]))}


def stats(s: Session) -> dict:
    counts = dict(s.execute(select(Incident.status, func.count()).group_by(Incident.status)).all())
    out: dict[str, int] = {}
    for st, n in counts.items():
        if st in PUBLIC_INCIDENT_STATUS:
            out[PUBLIC_INCIDENT_STATUS[st]] = out.get(PUBLIC_INCIDENT_STATUS[st], 0) + n
    return {"by_status": out, "note": "Counts include demonstration data where flagged on the map."}
