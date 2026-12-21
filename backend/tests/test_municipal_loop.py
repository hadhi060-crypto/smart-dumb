import io
import uuid

import pytest
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError

import helpers_ai as h
from database.session import new_session
from models import (AuditLog, CleanupSubmission, Incident, IncidentHistory, MunicipalCase, User,
                    VerificationRecord)
from test_review_incidents import build_world, post_event
from support import Client


def img(fmt="JPEG", size=(40, 30)):
    b = io.BytesIO()
    Image.new("RGB", size, (10, 120, 30)).save(b, format=fmt)
    return b.getvalue()


def jpeg_with_exif():
    b = io.BytesIO()
    ex = Image.Exif()
    ex[0x010F] = "SecretCameraMaker"
    Image.new("RGB", (20, 20)).save(b, format="JPEG", exif=ex)
    return b.getvalue()


@pytest.fixture()
def w(app, client_for, tmp_path):
    app.config["EVIDENCE_DIR"] = str(tmp_path)
    world = build_world(app, client_for, "recorded_video")
    world["off2"] = client_for("off2@x.org", ["municipal_officer"])
    world["off3"] = client_for("off3@x.org", ["municipal_officer"])
    world["evdir"] = tmp_path
    return world


def uid(app, email):
    with app.app_context(), new_session() as s:
        return str(s.scalar(select(User.id).where(User.email == email)))


def new_incident(w):
    eid = post_event(w)
    return w["reviewer"].post(f"/api/v1/events/{eid}/review", {"decision": "accepted", "reason": "valid"}).get_json()["incident_id"]


def upload(client, case_id, files, notes="cleaned", csrf=True):
    data = {"notes": notes, "photos": [(io.BytesIO(b), f"p{i}.jpg") for i, b in enumerate(files)]}
    hdr = {"X-CSRF-Token": client.csrf} if csrf else {}
    return client.http.post(f"/api/v1/cases/{case_id}/cleanup", data=data, headers=hdr,
                            content_type="multipart/form-data")


def to_cleanup(w):
    inc = new_incident(w)
    case = w["officer"].post(f"/api/v1/incidents/{inc}/cases").get_json()["id"]
    r = w["officer"].post(f"/api/v1/cases/{case}/assign", {"assignee_id": uid(w["app"], "off2@x.org")})
    assert r.status_code == 200, r.get_json()
    r = upload(w["off2"], case, [img()])
    assert r.status_code == 201, r.get_json()
    return inc, case


def inc_status(w, inc):
    return w["officer"].get(f"/api/v1/incidents/{inc}").get_json()["status"]


def test_full_loop_review_to_resolved_all_audited(w):
    inc, case = to_cleanup(w)
    assert inc_status(w, inc) == "cleanup_submitted"              # a submission is NOT a resolution (INV-05)
    r = w["off3"].post(f"/api/v1/cases/{case}/verify", {"outcome": "verified", "notes": "site is clean"})
    assert r.status_code == 200 and r.get_json()["status"] == "verified"
    assert inc_status(w, inc) == "resolved"
    with w["app"].app_context(), new_session() as s:
        actions = [a.action for a in s.scalars(select(AuditLog).order_by(AuditLog.created_at))]
        for a in ("event.review.accepted", "case.created", "case.assigned", "case.cleanup_submitted",
                  "case.verification.verified", "incident.resolved"):
            assert a in actions, a
        hist = [x.to_status for x in s.scalars(select(IncidentHistory).order_by(IncidentHistory.created_at))]
        assert hist == ["open", "in_progress", "cleanup_submitted", "resolved"]


def test_self_verification_rejected_by_service_and_by_database(w):
    inc, case = to_cleanup(w)
    r = w["off2"].post(f"/api/v1/cases/{case}/verify", {"outcome": "verified", "notes": "me"})
    assert r.status_code == 403 and r.get_json()["error"]["code"] == "self_verification"
    assert inc_status(w, inc) == "cleanup_submitted"
    with w["app"].app_context(), new_session() as s:
        assert "case.verification_denied_self" in {a.action for a in s.scalars(select(AuditLog))}
        sub = s.scalars(select(CleanupSubmission)).one()
        with pytest.raises(DBAPIError):                            # DB CHECK, bypassing the service entirely
            s.execute(VerificationRecord.__table__.insert().values(
                id=uuid.uuid4(), submission_id=sub.id, submitted_by=sub.submitted_by,
                verified_by=sub.submitted_by, outcome="verified"))


def test_db_blocks_resolution_and_case_verified_without_record(w):
    inc, case = to_cleanup(w)
    with w["app"].app_context(), new_session() as s:
        with pytest.raises(DBAPIError):
            s.execute(Incident.__table__.update().where(Incident.id == uuid.UUID(inc)).values(status="resolved"))
        s.rollback()
        with pytest.raises(DBAPIError):
            s.execute(MunicipalCase.__table__.update().where(MunicipalCase.id == uuid.UUID(case)).values(status="verified"))


def test_rejected_cleanup_reopens_then_reassign_then_verify(w):
    inc, case = to_cleanup(w)
    assert w["off3"].post(f"/api/v1/cases/{case}/verify", {"outcome": "rejected", "notes": ""}).status_code == 400
    r = w["off3"].post(f"/api/v1/cases/{case}/verify", {"outcome": "rejected", "notes": "still litter on the left"})
    assert r.status_code == 200 and r.get_json()["status"] == "rejected_cleanup"
    assert inc_status(w, inc) == "reopened"
    r = w["officer"].post(f"/api/v1/cases/{case}/assign", {"assignee_id": uid(w["app"], "off3@x.org")})
    assert r.status_code == 200 and r.get_json()["status"] == "reassigned"
    assert inc_status(w, inc) == "in_progress"
    assert upload(w["off3"], case, [img("PNG")]).status_code == 201
    # off3 now submitted; off2 (earlier submitter, not the latest) may verify
    r = w["off2"].post(f"/api/v1/cases/{case}/verify", {"outcome": "verified", "notes": "ok now"})
    assert r.status_code == 200 and inc_status(w, inc) == "resolved"


def test_invalid_transitions_and_permissions(w):
    inc = new_incident(w)
    case = w["officer"].post(f"/api/v1/incidents/{inc}/cases").get_json()["id"]
    assert w["officer"].post(f"/api/v1/incidents/{inc}/cases").status_code == 409            # one active case
    assert w["off2"].post(f"/api/v1/cases/{case}/verify", {"outcome": "verified"}).status_code == 409   # not submitted
    assert upload(w["off2"], case, [img()]).status_code == 409                               # not assigned yet
    w["officer"].post(f"/api/v1/cases/{case}/assign", {"assignee_id": uid(w["app"], "off2@x.org")})
    assert upload(w["off3"], case, [img()]).status_code == 403                               # not the assignee
    assert w["officer"].post(f"/api/v1/cases/{case}/assign", {"assignee_id": uid(w["app"], "off3@x.org")}).status_code == 409
    for c in (w["reviewer"], w["admin"]):                       # roles without case permissions
        assert c.post(f"/api/v1/incidents/{inc}/cases").status_code == 403
        assert c.post(f"/api/v1/cases/{case}/assign", {"assignee_id": uid(w["app"], "off2@x.org")}).status_code == 403
        assert c.post(f"/api/v1/cases/{case}/verify", {"outcome": "verified"}).status_code == 403
    assert Client(w["app"]).post(f"/api/v1/cases/{case}/verify", {"outcome": "verified"}).status_code == 401
    assert w["off3"].post(f"/api/v1/cases/{case}/verify", {"outcome": "verified"}, csrf=False).status_code == 403
    # AI client may not touch operations at all (INV-07)
    assert w["http"].post(f"/api/v1/incidents/{inc}/cases").status_code == 401


def test_upload_abuse(w):
    inc = new_incident(w)
    case = w["officer"].post(f"/api/v1/incidents/{inc}/cases").get_json()["id"]
    w["officer"].post(f"/api/v1/cases/{case}/assign", {"assignee_id": uid(w["app"], "off2@x.org")})
    c = w["off2"]
    assert upload(c, case, []).status_code == 400                                              # photo required
    assert upload(c, case, [b"MZ\x90\x00" + b"x" * 100]).status_code == 415                    # exe renamed .jpg
    assert upload(c, case, [b"<html><script>1</script></html>"]).status_code == 415
    assert upload(c, case, [b"\xff\xd8\xff" + b"garbage" * 10]).status_code == 415             # magic ok, not an image
    assert upload(c, case, [b"\xff\xd8\xff" + b"0" * (10 * 1024 * 1024 + 10)]).status_code == 413
    assert upload(c, case, [img()] * 6).status_code == 400
    assert upload(c, case, [img()], csrf=False).status_code == 403
    assert list((w["evdir"] / "cleanup").glob("*")) == [] if (w["evdir"] / "cleanup").exists() else True
    with w["app"].app_context(), new_session() as s:
        assert s.scalar(select(func.count()).select_from(CleanupSubmission)) == 0       # nothing half-saved


def test_upload_strips_exif_and_randomises_name_and_is_served_only_via_audited_endpoint(w):
    inc = new_incident(w)
    case = w["officer"].post(f"/api/v1/incidents/{inc}/cases").get_json()["id"]
    w["officer"].post(f"/api/v1/cases/{case}/assign", {"assignee_id": uid(w["app"], "off2@x.org")})
    src = jpeg_with_exif()
    assert b"SecretCameraMaker" in src
    assert upload(w["off2"], case, [src]).status_code == 201
    files = list((w["evdir"] / "cleanup").glob("*.jpg"))
    assert len(files) == 1 and files[0].name != "p0.jpg" and b"SecretCameraMaker" not in files[0].read_bytes()
    d = w["officer"].get(f"/api/v1/cases/{case}").get_json()
    asset = d["submissions"][0]["photo_asset_ids"][0]
    assert w["officer"].get(f"/api/v1/evidence/{asset}").status_code == 200
    assert w["reviewer"].get(f"/api/v1/evidence/{asset}").status_code == 200       # evidence.view
    assert Client(w["app"]).get(f"/api/v1/evidence/{asset}").status_code == 401
    assert w["officer"].get("/cleanup/" + files[0].name).status_code == 404       # not a static URL
