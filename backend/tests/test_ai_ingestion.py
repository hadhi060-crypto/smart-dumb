import time
import uuid

import pytest
from sqlalchemy import func, select

import helpers_ai as h
from support import Client, make_user
from database.session import new_session
from models import AiEvent, AuditLog, EvidenceAsset


@pytest.fixture()
def ai_app(app):
    app.config.update(h.APP_CFG)
    return app


@pytest.fixture()
def world(ai_app, client_for):
    """Admin + registered source/model/run + an HTTP client for the AI."""
    admin = client_for("admin@x.org", ["administrator"])
    model_id, run_id = h.bootstrap(ai_app, admin)
    return {"app": ai_app, "admin": admin, "http": ai_app.test_client(), "model": model_id, "run": run_id}


def count(app, model):
    with app.app_context(), new_session() as s:
        return s.scalar(select(func.count()).select_from(model))


# ---------- signature checks ----------
def test_valid_signature_creates_pending_review_event(world):
    p = h.event_payload(world["run"], world["model"])
    r = h.signed(world["http"], "/api/v1/ai/events", p)
    assert r.status_code == 201 and r.get_json()["status"] == "pending_review" and r.get_json()["created"] is True
    with world["app"].app_context(), new_session() as s:
        ev = s.scalar(select(AiEvent))
        assert ev.status == "pending_review" and ev.is_manual is False and ev.source_type == "recorded_video"


def test_bad_signature_gets_401(world):
    p = h.event_payload(world["run"], world["model"])
    r = h.signed(world["http"], "/api/v1/ai/events", p, secret="wrong-secret")
    assert r.status_code == 401 and r.get_json()["error"]["code"] == "invalid_signature"
    assert count(world["app"], AiEvent) == 0


def test_tampered_body_gets_401(world):
    import json
    p = h.event_payload(world["run"], world["model"])
    good = json.dumps(p).encode()
    sig_ts = str(int(time.time()))
    from security.hmac_auth import expected_signature
    sig = expected_signature(h.SECRET, "POST", "/api/v1/ai/events", sig_ts, good)
    tampered = good.replace(b"0.72", b"0.99")
    r = world["http"].post("/api/v1/ai/events", data=tampered, headers={
        "Content-Type": "application/json", "X-Client-Id": h.CLIENT_ID, "X-Timestamp": sig_ts, "X-Signature": sig})
    assert r.status_code == 401


def test_missing_headers_unknown_client_and_stale_timestamp(world):
    p = h.event_payload(world["run"], world["model"])
    assert world["http"].post("/api/v1/ai/events", json=p).status_code == 401
    assert h.signed(world["http"], "/api/v1/ai/events", p, client_id="intruder").status_code == 401
    r = h.signed(world["http"], "/api/v1/ai/events", p, ts=int(time.time()) - 3600)
    assert r.status_code == 401 and r.get_json()["error"]["code"] == "stale_timestamp"
    r = h.signed(world["http"], "/api/v1/ai/events", p, ts=int(time.time()) + 3600)
    assert r.status_code == 401


# ---------- idempotency ----------
def test_replay_returns_original_and_creates_no_duplicate(world):
    p = h.event_payload(world["run"], world["model"])
    first = h.signed(world["http"], "/api/v1/ai/events", p)
    second = h.signed(world["http"], "/api/v1/ai/events", p)
    assert first.status_code == 201 and second.status_code == 200
    assert first.get_json()["id"] == second.get_json()["id"] and second.get_json()["created"] is False
    assert count(world["app"], AiEvent) == 1


def test_replay_with_evidence_creates_no_duplicate_assets(world):
    ev = {"kind": "snapshot", "path": "2026/12/14/e1/snap.jpg", "sha256": "b" * 64, "bytes": 10, "captured_at": "2026-12-14T10:15:30Z"}
    p = h.event_payload(world["run"], world["model"], evidence=[ev], evidence_complete=True)
    h.signed(world["http"], "/api/v1/ai/events", p), h.signed(world["http"], "/api/v1/ai/events", p)
    assert count(world["app"], EvidenceAsset) == 1


def test_same_evidence_path_with_different_hash_is_a_conflict(world):
    ev = {"kind": "snapshot", "path": "x/snap.jpg", "sha256": "b" * 64, "bytes": 10, "captured_at": "2026-12-14T10:15:30Z"}
    h.signed(world["http"], "/api/v1/ai/events", h.event_payload(world["run"], world["model"], evidence=[ev]))
    bad = h.event_payload(world["run"], world["model"], evidence=[{**ev, "sha256": "c" * 64}])
    r = h.signed(world["http"], "/api/v1/ai/events", bad)
    assert r.status_code == 409 and count(world["app"], AiEvent) == 1


# ---------- validation ----------
def test_contract_violation_is_422_with_field_errors(world):
    p = h.event_payload(world["run"], world["model"], score=7, event_type="littering")
    r = h.signed(world["http"], "/api/v1/ai/events", p)
    err = r.get_json()["error"]
    assert r.status_code == 422 and err["code"] == "contract_violation"
    assert {d["path"] for d in err["details"]} >= {"score", "event_type"}


def test_probability_field_is_rejected(world):
    p = h.event_payload(world["run"], world["model"])
    p.pop("score"), p.update(probability=0.8)
    assert h.signed(world["http"], "/api/v1/ai/events", p).status_code == 422


def test_invalid_json_body_is_400(world):
    assert h.signed(world["http"], "/api/v1/ai/events", None, raw=b"{not json").status_code == 400


def test_unknown_run_rejected(world):
    p = h.event_payload(str(uuid.uuid4()), world["model"])
    assert h.signed(world["http"], "/api/v1/ai/events", p).status_code == 422


def test_source_type_must_match_the_run_inv12(world):
    p = h.event_payload(world["run"], world["model"], source_type="simulation")
    r = h.signed(world["http"], "/api/v1/ai/events", p)
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "source_type_mismatch"


def test_run_source_type_must_match_the_source_inv12(world):
    r = h.signed(world["http"], "/api/v1/ai/runs", {"id": str(uuid.uuid4()), "source_id": h.SRC_ID, "model_id": world["model"],
                                                  "source_type": "live_camera", "started_at": "2026-12-14T10:00:00Z"})
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "source_type_mismatch"


# ---------- audit + invariants ----------
def test_ingestion_is_audited_and_creates_no_incident(world):
    h.signed(world["http"], "/api/v1/ai/events", h.event_payload(world["run"], world["model"]))
    with world["app"].app_context(), new_session() as s:
        row = s.scalar(select(AuditLog).where(AuditLog.action == "ai.event_ingested"))
        assert row.actor_label == h.CLIENT_ID and row.classification == "system"
        from models import Incident
        assert s.scalar(select(func.count()).select_from(Incident)) == 0      # INV-03


def test_inv07_ai_identity_cannot_reach_admin_or_review_endpoints(world):
    http = world["http"]
    for path in ("/api/v1/users", "/api/v1/events", "/api/v1/monitoring/sources", "/api/v1/auth/me"):
        assert http.get(path, headers={"X-Client-Id": h.CLIENT_ID, "X-Timestamp": "1", "X-Signature": "x"}).status_code == 401


def test_human_session_cannot_post_ai_ingestion(world):
    r = world["admin"].post("/api/v1/ai/events", h.event_payload(world["run"], world["model"]))
    assert r.status_code == 401


def test_health_heartbeat_and_gap_recorded(world):
    r = h.signed(world["http"], "/api/v1/ai/health", {"component": "camera", "status": "gap", "source_id": h.SRC_ID,
                                                      "period_start": "2026-12-14T10:00:00Z", "period_end": "2026-12-14T10:05:00Z"})
    assert r.status_code == 204
    from models import SystemHealth
    with world["app"].app_context(), new_session() as s:
        row = s.scalar(select(SystemHealth))
        assert row.status == "gap" and row.period_end is not None            # INV-11


def test_finish_run(world):
    r = h.signed(world["http"], f"/api/v1/ai/runs/{world['run']}/finish",
                 {"status": "completed", "ended_at": "2026-12-14T10:30:00Z", "avg_fps": 17.5})
    assert r.status_code == 200 and r.get_json()["status"] == "completed"


# ---------- review read API (RBAC + provenance) ----------
def test_reviewer_sees_event_with_provenance_and_no_file_paths(world):
    h.signed(world["http"], "/api/v1/ai/events", h.event_payload(
        world["run"], world["model"], evidence=[{"kind": "clip", "path": "a/b/clip.mp4", "sha256": "d" * 64, "bytes": 99,
                                                  "captured_at": "2026-12-14T10:15:30Z"}], evidence_complete=True))
    make_user(world["app"], "rev@x.org", ["ai_reviewer"])
    rev = Client(world["app"]); rev.login("rev@x.org")
    lst = rev.get("/api/v1/events?status=pending_review").get_json()
    assert lst["total"] == 1 and lst["items"][0]["source_type"] == "recorded_video"
    d = rev.get(f"/api/v1/events/{lst['items'][0]['id']}").get_json()
    assert d["model"]["weights_sha256"] == "a" * 64 and d["source"]["name"] == "clip.mp4"
    assert d["run"]["source_type"] == "recorded_video" and d["status"] == "pending_review"
    assert d["evidence"][0]["sha256"] == "d" * 64
    assert "a/b/clip.mp4" not in str(d)                                      # no path leaks (served only via audited endpoint)


@pytest.mark.parametrize("role", ["administrator", "municipal_officer", "citizen", "ai_system_client"])
def test_non_reviewers_are_denied_the_review_queue(world, role):
    c = Client(world["app"]); make_user(world["app"], f"{role}@x.org", [role]); c.login(f"{role}@x.org")
    assert c.get("/api/v1/events").status_code == 403


def test_anonymous_denied_review_queue(world):
    assert world["http"].get("/api/v1/events").status_code == 401


def test_list_filters_by_source_type(world):
    h.signed(world["http"], "/api/v1/ai/events", h.event_payload(world["run"], world["model"]))
    make_user(world["app"], "rev@x.org", ["ai_reviewer"])
    rev = Client(world["app"]); rev.login("rev@x.org")
    assert rev.get("/api/v1/events?source_type=simulation").get_json()["total"] == 0
    assert rev.get("/api/v1/events?source_type=recorded_video").get_json()["total"] == 1
    assert rev.get("/api/v1/events?source_type=webcam").status_code == 422


def test_credentials_in_source_uri_rejected(world):
    r = world["admin"].post("/api/v1/monitoring/sources",
                            {"name": "cam", "source_type": "live_camera", "uri_ref": "rtsp://user:pw@10.0.0.5/stream"})
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "credentials_in_uri"


# ---------- zones ----------
def test_admin_registers_zone_and_event_may_reference_it(world):
    loc = world["admin"].post("/api/v1/monitoring/locations", {"name": "College site", "latitude": 12.9, "longitude": 77.6}).get_json()
    zid = str(uuid.uuid4())
    poly = [[0, 0], [100, 0], [100, 100], [0, 100]]
    r = world["admin"].post("/api/v1/monitoring/zones", {"id": zid, "location_id": loc["id"], "name": "dump corner", "image_polygon": poly})
    assert r.status_code == 201 and r.get_json()["image_polygon"] == poly
    assert world["admin"].post("/api/v1/monitoring/zones", {"id": zid, "location_id": loc["id"], "name": "x", "image_polygon": poly}).status_code == 409
    ok = h.signed(world["http"], "/api/v1/ai/events", h.event_payload(world["run"], world["model"], zone_id=zid))
    assert ok.status_code == 201
    bad = h.signed(world["http"], "/api/v1/ai/events", h.event_payload(world["run"], world["model"], zone_id=str(uuid.uuid4())))
    assert bad.status_code == 422 and bad.get_json()["error"]["code"] == "reference_error"


def test_zone_validation_and_rbac(world, client_for):
    loc = world["admin"].post("/api/v1/monitoring/locations", {"name": "L", "latitude": 1, "longitude": 1}).get_json()
    assert world["admin"].post("/api/v1/monitoring/zones", {"location_id": loc["id"], "name": "z", "image_polygon": [[0, 0], [1, 1]]}).status_code == 422
    assert world["admin"].post("/api/v1/monitoring/zones", {"location_id": str(uuid.uuid4()), "name": "z", "image_polygon": [[0, 0], [1, 0], [1, 1]]}).status_code == 422
    rev = client_for("r@x.org", ["ai_reviewer"])
    assert rev.post("/api/v1/monitoring/zones", {"location_id": loc["id"], "name": "z", "image_polygon": [[0, 0], [1, 0], [1, 1]]}).status_code == 403
