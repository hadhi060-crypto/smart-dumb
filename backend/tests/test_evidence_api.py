import hashlib
import json
import uuid

import pytest
from sqlalchemy import select

import helpers_ai as h
from support import Client, make_user
from database.session import new_session
from models import AuditLog, EvidenceAsset
from services import evidence_service

SNAP = b"\xff\xd8\xff\xe0" + b"snapshot-bytes" * 50
CLIP = b"\x00\x00\x00\x18ftypmp42" + b"clip-bytes" * 500


@pytest.fixture()
def ev(app, client_for, tmp_path):
    app.config.update(h.APP_CFG)
    app.config["EVIDENCE_DIR"] = str(tmp_path / "evidence")
    root = tmp_path / "evidence"
    d = root / "2026" / "12" / "14" / "evt1"
    d.mkdir(parents=True)
    (d / "snapshot.jpg").write_bytes(SNAP)
    (d / "clip.mp4").write_bytes(CLIP)
    admin = client_for("admin@x.org", ["administrator"])
    model_id, run_id = h.bootstrap(app, admin)
    rows = [{"kind": "snapshot", "path": "2026/12/14/evt1/snapshot.jpg", "sha256": hashlib.sha256(SNAP).hexdigest(), "bytes": len(SNAP), "captured_at": "2026-12-14T10:15:30Z"},
            {"kind": "clip", "path": "2026/12/14/evt1/clip.mp4", "sha256": hashlib.sha256(CLIP).hexdigest(), "bytes": len(CLIP), "captured_at": "2026-12-14T10:15:25Z"}]
    r = h.signed(app.test_client(), "/api/v1/ai/events", h.event_payload(run_id, model_id, evidence=rows, evidence_complete=True))
    assert r.status_code == 201
    with app.app_context(), new_session() as s:
        ids = {a.kind: str(a.id) for a in s.scalars(select(EvidenceAsset))}
    make_user(app, "rev@x.org", ["ai_reviewer"])
    rev = Client(app); rev.login("rev@x.org")
    return {"app": app, "root": root, "ids": ids, "rev": rev, "admin": admin}


def audits(app, action):
    with app.app_context(), new_session() as s:
        return list(s.scalars(select(AuditLog).where(AuditLog.action == action)))


# ---------- authorised retrieval ----------
def test_reviewer_gets_snapshot_with_safe_headers_and_an_audit_row(ev):
    r = ev["rev"].get(f"/api/v1/evidence/{ev['ids']['snapshot']}")
    assert r.status_code == 200 and r.data == SNAP and r.mimetype == "image/jpeg"
    assert r.headers["Cache-Control"] == "no-store" and r.headers["X-Content-Type-Options"] == "nosniff"
    rows = audits(ev["app"], "evidence.accessed")
    assert len(rows) == 1 and rows[0].actor_id is not None and str(rows[0].entity_id) == ev["ids"]["snapshot"]


def test_clip_supports_range_requests_and_audits_once_per_viewing(ev):
    url = f"/api/v1/evidence/{ev['ids']['clip']}"
    first = ev["rev"].http.get(url, headers={"Range": "bytes=0-99"})
    nxt = ev["rev"].http.get(url, headers={"Range": "bytes=100-199"})
    assert first.status_code == nxt.status_code == 206 and first.data == CLIP[:100] and nxt.data == CLIP[100:200]
    assert first.mimetype == "video/mp4"
    assert len(audits(ev["app"], "evidence.accessed")) == 1


def test_event_detail_exposes_asset_ids_so_the_ui_can_request_them(ev):
    eid = ev["rev"].get("/api/v1/events").get_json()["items"][0]["id"]
    d = ev["rev"].get(f"/api/v1/events/{eid}").get_json()
    assert {a["id"] for a in d["evidence"]} == set(ev["ids"].values())
    assert "evt1" not in json.dumps(d)                                   # directory names / paths never leak


# ---------- authorisation ----------
@pytest.mark.parametrize("role,expected", [("ai_reviewer", 200), ("municipal_officer", 200), ("administrator", 403),
                                           ("citizen", 403), ("ai_system_client", 403)])
def test_evidence_rbac_matrix(ev, role, expected):
    make_user(ev["app"], f"{role}@x.org", [role]); c = Client(ev["app"]); c.login(f"{role}@x.org")
    assert c.get(f"/api/v1/evidence/{ev['ids']['snapshot']}").status_code == expected


def test_anonymous_gets_401_and_nothing_is_served(ev):
    assert ev["app"].test_client().get(f"/api/v1/evidence/{ev['ids']['snapshot']}").status_code == 401


def test_ai_hmac_identity_cannot_read_evidence(ev):
    r = ev["app"].test_client().get(f"/api/v1/evidence/{ev['ids']['snapshot']}",
                                    headers={"X-Client-Id": h.CLIENT_ID, "X-Timestamp": "1", "X-Signature": "x"})
    assert r.status_code == 401


def test_unknown_asset_404(ev):
    assert ev["rev"].get(f"/api/v1/evidence/{uuid.uuid4()}").status_code == 404


# ---------- integrity (INV-13) ----------
def test_tampered_file_is_detected_not_served_and_audited_as_security(ev):
    f = ev["root"] / "2026/12/14/evt1/snapshot.jpg"
    f.write_bytes(SNAP[:-1] + b"X")                                       # flip the last byte
    r = ev["rev"].get(f"/api/v1/evidence/{ev['ids']['snapshot']}")
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "evidence_integrity_failure"
    assert SNAP[:20] not in r.data
    row = audits(ev["app"], "evidence.hash_mismatch")[0]
    assert row.classification == "security" and row.details["expected_sha256"] != row.details["actual_sha256"]
    assert audits(ev["app"], "evidence.accessed") == []                  # a failed check is not an "access"


def test_missing_file_is_404_and_audited(ev):
    (ev["root"] / "2026/12/14/evt1/clip.mp4").unlink()
    r = ev["rev"].get(f"/api/v1/evidence/{ev['ids']['clip']}")
    assert r.status_code == 404 and r.get_json()["error"]["code"] == "evidence_file_missing"
    assert len(audits(ev["app"], "evidence.file_missing")) == 1


@pytest.mark.parametrize("bad", ["../secret.txt", "..\\secret.txt", "/etc/passwd", "C:/Windows/win.ini", "a/../../secret.txt"])
def test_path_traversal_in_stored_metadata_is_refused(ev, tmp_path, bad):
    (tmp_path / "secret.txt").write_text("top secret")
    with ev["app"].app_context(), new_session() as s:
        a = EvidenceAsset(kind="snapshot", relative_path=bad, sha256=hashlib.sha256(b"top secret").hexdigest(), size_bytes=10)
        s.add(a); s.commit(); aid = str(a.id)
    r = ev["rev"].get(f"/api/v1/evidence/{aid}")
    assert r.status_code == 409 and b"top secret" not in r.data
    assert len(audits(ev["app"], "evidence.path_rejected")) == 1


# ---------- never a static URL ----------
def test_no_static_route_or_guessable_url_reaches_evidence(ev):
    c = ev["app"].test_client()
    for url in ["/static/2026/12/14/evt1/snapshot.jpg", "/2026/12/14/evt1/snapshot.jpg", "/evidence/2026/12/14/evt1/snapshot.jpg",
                "/evidence-store/2026/12/14/evt1/snapshot.jpg", "/api/v1/evidence/2026/12/14/evt1/snapshot.jpg",
                "/api/v1/evidence/..%2f..%2fapp.py", "/api/v1/evidence"]:
        r = c.get(url)
        assert r.status_code in (404, 405, 308) and SNAP not in r.data, url
    assert not any("static" in r.rule for r in ev["app"].url_map.iter_rules())


# ---------- reconciliation ----------
def reconcile(ev):
    with ev["app"].app_context(), new_session() as s:
        return evidence_service.reconcile(s, ev["root"])


def test_reconcile_clean(ev):
    rep = reconcile(ev)
    assert rep.ok and rep.checked_metadata == 2 and rep.checked_files == 2


def test_reconcile_finds_orphan_file_orphan_metadata_and_tampering(ev):
    (ev["root"] / "2026/12/14/evt1/stray.bin").write_bytes(b"nobody recorded me")       # orphan file
    (ev["root"] / "2026/12/14/evt1/clip.mp4").unlink()                                 # orphan metadata
    (ev["root"] / "2026/12/14/evt1/snapshot.jpg").write_bytes(b"tampered")             # mismatch
    rep = reconcile(ev)
    assert not rep.ok
    assert rep.orphan_files == ["2026/12/14/evt1/stray.bin"]
    assert rep.orphan_metadata == ["2026/12/14/evt1/clip.mp4"]
    assert rep.mismatches == ["2026/12/14/evt1/snapshot.jpg"]
    assert len(audits(ev["app"], "evidence.reconciled")) == 1


def test_reconcile_cli_exit_codes_and_json(ev):
    runner = ev["app"].test_cli_runner()
    ok = runner.invoke(args=["reconcile-evidence", "--json"])
    assert ok.exit_code == 0 and json.loads(ok.output)["ok"] is True
    (ev["root"] / "2026/12/14/evt1/stray.bin").write_bytes(b"x")
    bad = runner.invoke(args=["reconcile-evidence"])
    assert bad.exit_code == 1 and "ORPHAN FILE" in bad.output and "stray.bin" in bad.output
