import uuid

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import func, select

import helpers_ai as h
from database.session import new_session
from models import (AiEvent, AuditLog, Camera, Incident, IncidentEvent, IncidentHistory, Location, MonitoringZone,
                    VideoSource)


def build_world(app, client_for, source_type):
    app.config.update(h.APP_CFG)
    admin = client_for("admin@x.org", ["administrator"])
    model_id, run_id = h.bootstrap(app, admin, source_type)
    # give the source a physical location so incidents get a point
    with app.app_context(), new_session() as s:
        loc = Location(name="Test site", geom=WKTElement("POINT(77.5000 12.9000)", srid=4326))
        s.add(loc)
        s.flush()
        cam = Camera(location_id=loc.id, name="cam")
        s.add(cam)
        s.flush()
        s.get(VideoSource, uuid.UUID(h.SRC_ID)).camera_id = cam.id
        zone = MonitoringZone(location_id=loc.id, name="z1")
        s.add(zone)
        s.commit()
        zone_id = str(zone.id)
    return {"app": app, "http": app.test_client(), "model": model_id, "run": run_id, "zone": zone_id,
            "reviewer": client_for("rev@x.org", ["ai_reviewer"]),
            "officer": client_for("off@x.org", ["municipal_officer"]), "admin": admin}


@pytest.fixture()
def world(app, client_for):
    return build_world(app, client_for, "recorded_video")


@pytest.fixture()
def sim_world(app, client_for):
    return build_world(app, client_for, "simulation")


def post_event(w, **chg):
    r = h.signed(w["http"], "/api/v1/ai/events", h.event_payload(w["run"], w["model"], **chg))
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"]


def n(app, model):
    with app.app_context(), new_session() as s:
        return s.scalar(select(func.count()).select_from(model))


def test_accept_creates_separate_incident_with_history_and_audit(world):
    eid = post_event(world)
    assert n(world["app"], Incident) == 0          # INV-03: ingestion alone never creates an incident
    r = world["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "accepted", "reason": "clear dumping"})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["incident_created"] is True and body["status"] == "accepted"
    with world["app"].app_context(), new_session() as s:
        inc = s.get(Incident, uuid.UUID(body["incident_id"]))
        assert inc.status == "open" and inc.geom is not None and inc.id != uuid.UUID(eid)
        assert s.scalar(select(func.count()).select_from(IncidentHistory)) == 1
        acts = {a.action for a in s.scalars(select(AuditLog))}
        assert "event.review.accepted" in acts


def test_reason_required_and_invalid_transition_blocked(world):
    eid = post_event(world)
    r = world["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "rejected", "reason": "   "})
    assert r.status_code in (400, 422)
    assert world["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "rejected", "reason": "false alarm"}).status_code == 200
    r = world["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "accepted", "reason": "changed my mind"})
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "invalid_transition"
    assert n(world["app"], Incident) == 0


def test_needs_more_evidence_then_accept(world):
    eid = post_event(world)
    assert world["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "needs_more_evidence", "reason": "blurry"}).status_code == 200
    assert world["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "accepted", "reason": "clip is clear"}).status_code == 200
    assert n(world["app"], Incident) == 1


def test_second_event_same_zone_correlates_to_one_incident(world):
    e1, e2 = post_event(world, zone_id=world["zone"]), post_event(world, zone_id=world["zone"])
    a = world["reviewer"].post(f"/api/v1/events/{e1}/review", {"decision": "accepted", "reason": "ok one"}).get_json()
    b = world["reviewer"].post(f"/api/v1/events/{e2}/review", {"decision": "accepted", "reason": "ok two"}).get_json()
    assert a["incident_created"] and not b["incident_created"] and a["incident_id"] == b["incident_id"]
    assert n(world["app"], Incident) == 1 and n(world["app"], IncidentEvent) == 2


def test_event_far_in_time_does_not_correlate(world):
    e1 = post_event(world, zone_id=world["zone"])
    e2 = post_event(world, zone_id=world["zone"], started_at="2026-12-20T10:15:30Z")
    world["reviewer"].post(f"/api/v1/events/{e1}/review", {"decision": "accepted", "reason": "ok one"})
    world["reviewer"].post(f"/api/v1/events/{e2}/review", {"decision": "accepted", "reason": "ok two"})
    assert n(world["app"], Incident) == 2


def test_proximity_correlation_without_zone(world):
    e1, e2 = post_event(world), post_event(world)       # same camera location, no zone -> within 50 m
    world["reviewer"].post(f"/api/v1/events/{e1}/review", {"decision": "accepted", "reason": "ok one"})
    world["reviewer"].post(f"/api/v1/events/{e2}/review", {"decision": "accepted", "reason": "ok two"})
    assert n(world["app"], Incident) == 1


def test_rbac_on_review_and_incident_endpoints(world, client_for):
    eid = post_event(world)
    url = f"/api/v1/events/{eid}/review"
    body = {"decision": "accepted", "reason": "valid reason"}
    assert world["officer"].post(url, body).status_code == 403
    assert world["admin"].post(url, body).status_code == 403
    from support import Client
    assert Client(world["app"]).post(url, body).status_code == 401
    assert world["http"].post(url, json=body).status_code == 401      # AI client cannot create outcomes (INV-07)
    assert world["reviewer"].post(url, body, csrf=False).status_code == 403   # CSRF
    assert world["admin"].get("/api/v1/incidents").status_code == 403
    assert world["officer"].get("/api/v1/incidents").status_code == 200


def test_incident_detail_flags_test_data_and_source_type(sim_world):
    world = sim_world
    eid = post_event(world, source_type="simulation")
    r = world["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "accepted", "reason": "sim ok"}).get_json()
    d = world["officer"].get(f"/api/v1/incidents/{r['incident_id']}").get_json()
    assert d["has_test_data"] is True and d["source_types"] == ["simulation"]
    assert d["events"][0]["is_test_data"] is True and len(d["history"]) == 1


def test_resolved_cannot_be_set_manually_and_db_trigger_blocks_it(world):
    eid = post_event(world)
    inc_id = world["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "accepted", "reason": "ok ok"}).get_json()["incident_id"]
    r = world["officer"].post(f"/api/v1/incidents/{inc_id}/status", {"status": "resolved", "reason": "cleaned"})
    assert r.status_code == 409
    from sqlalchemy.exc import DBAPIError
    with world["app"].app_context(), new_session() as s:
        with pytest.raises(DBAPIError):
            s.execute(Incident.__table__.update().where(Incident.id == uuid.UUID(inc_id)).values(status="resolved"))
