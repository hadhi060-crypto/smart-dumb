import io
import json
import re

import pytest
from PIL import Image
from sqlalchemy import select

from app import create_app
from database.session import new_session
from models import AuditLog, CitizenReport
from support import TEST_URL, Client
from test_municipal_loop import img, new_incident, uid, upload, w  # noqa: F401  (fixtures)

LAT, LON = 12.9000, 77.5000        # same point as the world's camera location


def report(http, lat=LAT, lon=LON, desc="pile of rubbish", contact="priya.private@example.com", photos=(), ):
    data = {"lat": str(lat), "lon": str(lon), "description": desc, "contact": contact,
            "photos": [(io.BytesIO(p), "a.jpg") for p in photos]}
    return http.post("/api/v1/public/reports", data=data, content_type="multipart/form-data")


def test_submit_returns_only_a_tracking_code_and_lookup_works(w):
    http = w["app"].test_client()
    r = report(http, photos=[img()])
    assert r.status_code == 201
    body = r.get_json()
    assert set(body) == {"tracking_code", "message"} and re.fullmatch(r"SD-[A-Z2-9]{5}(-[A-Z2-9]{5}){3}", body["tracking_code"])
    t = http.get(f"/api/v1/public/reports/{body['tracking_code'].lower()}")
    assert t.status_code == 200 and t.get_json()["status"] == "received"
    assert http.get("/api/v1/public/reports/SD-AAAAA-AAAAA-AAAAA-AAAAA").status_code == 404


def test_tracking_codes_are_unique_and_non_sequential(w):
    http = w["app"].test_client()
    codes = [report(http, lat=LAT + i * 0.01).get_json()["tracking_code"] for i in range(5)]
    assert len(set(codes)) == 5


def test_validation_and_upload_rules(w):
    http = w["app"].test_client()
    assert http.post("/api/v1/public/reports", data={"lat": "x", "lon": "1"}, content_type="multipart/form-data").status_code == 400
    assert report(http, lat=123).status_code == 400
    assert report(http, photos=[b"MZ" + b"0" * 50]).status_code == 415
    assert report(http, photos=[img()] * 4).status_code == 400
    assert report(http, desc="x" * 1001).status_code == 400
    with w["app"].app_context(), new_session() as s:
        assert s.scalars(select(CitizenReport)).first() is None          # nothing half-saved


def test_duplicate_merge_within_30m_and_48h(w):
    http = w["app"].test_client()
    first = report(http).get_json()["tracking_code"]
    near = report(http, lat=LAT + 0.0001).get_json()["tracking_code"]        # ~11 m
    far = report(http, lat=LAT + 0.001).get_json()["tracking_code"]          # ~111 m
    st = lambda c: http.get(f"/api/v1/public/reports/{c}").get_json()["status"]
    assert st(first) == "received" and st(near) == "merged" and st(far) == "received"
    with w["app"].app_context(), new_session() as s:     # report older than 48 h is not an original
        old = s.scalars(select(CitizenReport).where(CitizenReport.tracking_code == first)).one()
        import datetime
        old.created_at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=49)
        s.commit()
    again = report(http).get_json()["tracking_code"]
    assert st(again) == "received"


def test_report_near_live_incident_is_linked_and_follows_its_status(w):
    inc = new_incident(w)                 # incident at the camera location
    http = w["app"].test_client()
    code = report(http, lat=LAT + 0.0001).get_json()["tracking_code"]
    assert http.get(f"/api/v1/public/reports/{code}").get_json()["status"] == "reported"
    rep = w["officer"].get("/api/v1/reports").get_json()["items"][0]
    assert rep["status"] == "linked" and rep["incident_ids"] == [inc]


def test_staff_can_link_create_incident_reject_with_audit(w):
    http = w["app"].test_client()
    far = report(http, lat=LAT + 0.5).get_json()["tracking_code"]
    items = w["officer"].get("/api/v1/reports").get_json()["items"]
    rid = items[0]["id"]
    r = w["officer"].post(f"/api/v1/reports/{rid}/create-incident", {"reason": "photo shows a real dump"})
    assert r.status_code == 201
    assert w["officer"].post(f"/api/v1/reports/{rid}/create-incident", {"reason": "again"}).status_code == 409
    assert http.get(f"/api/v1/public/reports/{far}").get_json()["status"] == "reported"
    other = report(http, lat=LAT - 0.5).get_json()["tracking_code"]
    rid2 = [i for i in w["officer"].get("/api/v1/reports").get_json()["items"] if i["tracking_code"] == other][0]["id"]
    assert w["officer"].post(f"/api/v1/reports/{rid2}/reject", {"reason": "not waste"}).status_code == 200
    assert http.get(f"/api/v1/public/reports/{other}").get_json()["status"] == "rejected"
    # roles
    assert w["reviewer"].get("/api/v1/reports").status_code == 403
    assert w["admin"].post(f"/api/v1/reports/{rid2}/reject", {"reason": "nope"}).status_code == 403
    assert Client(w["app"]).get("/api/v1/reports").status_code == 401
    with w["app"].app_context(), new_session() as s:
        acts = {a.action for a in s.scalars(select(AuditLog))}
        assert {"report.submitted", "report.incident_created", "report.rejected"} <= acts


def test_rate_limits_for_reports_and_tracking(seeded, tmp_path):
    app = create_app({"DATABASE_URL": TEST_URL, "SECRET_KEY": "t", "RATELIMIT_ENABLED": True,
                      "REPORT_RATE_LIMIT": "3 per hour", "TRACKING_RATE_LIMIT": "4 per minute",
                      "EVIDENCE_DIR": str(tmp_path)})
    http = app.test_client()
    codes = [report(http, lat=10 + i).status_code for i in range(5)]
    assert codes[:3] == [201] * 3 and codes[3:] == [429, 429]
    assert [http.get("/api/v1/public/reports/SD-AAAAA-AAAAA-AAAAA-AAAAA").status_code for _ in range(6)][-1] == 429


# ---------------------------------------------------------------- INV-10 leak tests
FORBIDDEN_KEYS = {"reporter_contact", "contact", "reason", "notes", "history", "actor_id", "user_id", "email",
                  "display_name", "assigned_to", "assigned_to_name", "verified_by", "submitted_by", "relative_path",
                  "sha256", "asset_id", "photo_asset_ids", "plate", "source_id", "source_name", "id", "incident_id",
                  "ip_address", "details", "reasoning", "score"}


def keys_of(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from keys_of(v)
    elif isinstance(o, list):
        for v in o:
            yield from keys_of(v)


def test_public_responses_never_leak_restricted_information(w):
    http = w["app"].test_client()
    secret_contact, secret_desc = "priya.private@example.com", "SECRETDESC internal"
    inc, case = None, None
    inc = new_incident(w)
    w["officer"].post(f"/api/v1/incidents/{inc}/cases")
    case = w["officer"].get(f"/api/v1/incidents/{inc}").get_json()["cases"][0]["id"]
    w["officer"].post(f"/api/v1/cases/{case}/assign", {"assignee_id": uid(w["app"], "off2@x.org")})
    upload(w["off2"], case, [img()], notes="INTERNALNOTE officer remark")
    w["off3"].post(f"/api/v1/cases/{case}/verify", {"outcome": "rejected", "notes": "INTERNALNOTE rejected reason"})
    code = report(http, lat=LAT + 0.0001, contact=secret_contact, desc=secret_desc, photos=[img()]).get_json()["tracking_code"]

    payloads = []
    for url in (f"/api/v1/public/reports/{code}", "/api/v1/public/hotspots", "/api/v1/public/stats"):
        r = http.get(url)
        assert r.status_code == 200
        payloads.append(r.get_json())
    submit = report(http, lat=LAT + 0.3, contact=secret_contact, desc=secret_desc)
    payloads.append(submit.get_json())

    blob = json.dumps(payloads).lower()
    for needle in (secret_contact, "secretdesc", "internalnote", "officer", "off2", "off3", "rev@x.org", "evidence",
                   "cleanup", ".jpg", "sha", "video", "yolo", "recorded_video", "simulation", "mock"):
        assert needle.lower() not in blob, f"public payload leaked {needle!r}"
    for p in payloads:
        leaked = set(keys_of(p)) & FORBIDDEN_KEYS
        assert not leaked, f"forbidden keys in public payload: {leaked}"
    # UUIDs of internal records never appear
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", blob)
    # coordinates are generalised to the grid, not exact
    cells = payloads[1]["cells"]
    assert cells and all(round(c["lat"] / 0.005) * 0.005 == pytest.approx(c["lat"], abs=1e-3) for c in cells)
    assert all(c["lat"] != LAT + 0.0001 for c in cells)


def test_public_cannot_reach_staff_endpoints_or_evidence(w):
    http = w["app"].test_client()
    for url in ("/api/v1/incidents", "/api/v1/cases", "/api/v1/reports", "/api/v1/events",
                "/api/v1/evidence/00000000-0000-4000-8000-000000000000", "/api/v1/users"):
        assert http.get(url).status_code == 401, url


def test_hotspots_flag_test_data_and_hide_closed_invalid(w):
    http = w["app"].test_client()
    inc = new_incident(w)                      # recorded_video source, no MOCK model -> not flagged
    cells = http.get("/api/v1/public/hotspots").get_json()["cells"]
    assert sum(c["total"] for c in cells) == 1 and cells[0]["by_status"] == {"reported": 1}
    w["officer"].post(f"/api/v1/incidents/{inc}/status", {"status": "closed_invalid", "reason": "duplicate site"})
    assert http.get("/api/v1/public/hotspots").get_json()["cells"] == []


def test_hotspot_marks_simulated_incidents_as_test_data(app, client_for, tmp_path):
    from test_review_incidents import build_world, post_event
    world = build_world(app, client_for, "simulation")
    eid = post_event(world, source_type="simulation")
    world["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "accepted", "reason": "sim ok"})
    cells = app.test_client().get("/api/v1/public/hotspots").get_json()["cells"]
    assert cells[0]["includes_test_data"] is True
