"""End-to-end acceptance (Phases 4-5): staged SIMULATION clip -> real YOLO on GPU -> tracks -> event state machine ->
evidence clip+snapshot (SHA-256) -> outbox -> HMAC -> backend -> PostGIS -> reviewer plays evidence -> tamper is detected.

Run:  .venv\\Scripts\\python tests\\end_to_end\\run_vertical_slice.py [--keep-running]
Uses the DEV database and EVIDENCE_DIR from .env. The clip is STAGED (datasets/sim_bottle_drop.json) so everything is
labelled `simulation`; this proves the plumbing, it is NOT a real-world accuracy result. Exit code 0 only if all checks pass.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ai-engine")]
os.environ.setdefault("PYTHONUTF8", "1")

import requests  # noqa: E402
from sqlalchemy import func, select  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

import config  # noqa: E402  (loads .env)
from app import create_app  # noqa: E402
from database.session import new_session  # noqa: E402
from middleware.errors import ApiError  # noqa: E402
from models import AuditLog, Incident  # noqa: E402
from services import evidence_service, rbac_service, user_service  # noqa: E402

DEMO_PW = "DemoPassword-2026!"          # dev-only credential for local demo users
CLIP = ROOT / "datasets" / "sim_bottle_drop.mp4"
ZONES = ROOT / "ai-engine" / "configuration" / "zones" / "full_frame_768x432.json"
checks: list[tuple[str, bool, str]] = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))


def ensure_user(app, email, roles):
    with app.app_context(), new_session() as s:
        rbac_service.seed_rbac(s)
        try:
            user_service.create_user(s, None, email, DEMO_PW, email.split("@")[0], roles)
        except ApiError as e:
            if e.code != "email_taken":
                raise


class Sess:
    def __init__(self, base):
        self.base, self.http, self.csrf = base, requests.Session(), None

    def login(self, email):
        r = self.http.post(f"{self.base}/api/v1/auth/login", json={"email": email, "password": DEMO_PW})
        self.csrf = r.json().get("csrf_token") if r.ok else None
        return r

    def req(self, method, path, **kw):
        h = {"X-CSRF-Token": self.csrf} if self.csrf and method != "GET" else {}
        h.update(kw.pop("headers", {}))
        return self.http.request(method, f"{self.base}/api/v1{path}", headers=h, **kw)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep-running", action="store_true", help="leave the backend on port 5000 for the UI demo")
    args = ap.parse_args()
    if not CLIP.exists():
        print("missing", CLIP, "- run infrastructure/scripts/make_simulation_clip.py"); return 2

    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT / "backend", check=True)
    app = create_app({"RATELIMIT_ENABLED": False})
    evidence_root = Path(app.config["EVIDENCE_DIR"]).resolve()
    srv = make_server("127.0.0.1", 5000 if args.keep_running else 0, app, threaded=True)
    base = f"http://127.0.0.1:{srv.server_port}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for email, roles in (("admin@smartdump.local", ["administrator"]), ("reviewer@smartdump.local", ["ai_reviewer"]),
                         ("officer@smartdump.local", ["municipal_officer"])):
        ensure_user(app, email, roles)

    admin = Sess(base); check("admin can log in", admin.login("admin@smartdump.local").ok)
    zone_cfg = json.loads(ZONES.read_text())["zones"][0]
    source_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"file:{CLIP.resolve()}"))        # same formula as FileSource
    loc = admin.req("POST", "/monitoring/locations", json={"name": "Simulation test site", "latitude": 12.97, "longitude": 77.59})
    check("location registered", loc.status_code == 201)
    s1 = admin.req("POST", "/monitoring/sources", json={"id": source_id, "name": CLIP.name, "source_type": "simulation"})
    check("simulation source registered (or already present)", s1.status_code in (201, 409), f"http {s1.status_code}")
    z = admin.req("POST", "/monitoring/zones", json={"id": zone_cfg["zone_id"], "location_id": loc.json()["id"], "source_id": source_id,
                                                     "name": zone_cfg["name"], "image_polygon": zone_cfg["polygon"]})
    check("zone registered (or already present)", z.status_code in (201, 409), f"http {z.status_code}")

    outbox = ROOT / "ai-engine" / "runs" / f"e2e-outbox-{uuid.uuid4().hex[:8]}.sqlite"
    cmd = [sys.executable, "-m", "smartdump_ai.run", "--video", str(CLIP), "--source-type", "simulation", "--zones", str(ZONES),
           "--backend-url", base, "--require-gpu", "--outbox", str(outbox), "--evidence-dir", str(evidence_root)]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=ROOT / "ai-engine", capture_output=True, text=True, env={**os.environ, "PYTHONUTF8": "1", "YOLO_CONFIG_DIR": "D:/smartdump-tmp/yolo"})
    print((p.stderr + p.stdout)[-900:])
    check("AI pipeline exited 0 on the GPU (--require-gpu)", p.returncode == 0, f"{time.time() - t0:.0f}s")
    check("outbox fully delivered", "fully delivered" in p.stdout)

    rev = Sess(base); check("reviewer can log in", rev.login("reviewer@smartdump.local").ok)
    items = rev.req("GET", "/events?source_type=simulation&limit=200").json()["items"]
    mine = [e for e in items if e["source_name"] == CLIP.name and e["event_type"] == "suspected_dumping"]
    check("a suspected_dumping candidate from the staged clip is pending review", any(e["status"] == "pending_review" for e in mine), f"{len(mine)} in queue")
    check("candidates are labelled simulation (INV-12)", all(e["source_type"] == "simulation" for e in mine))
    ev = max(mine, key=lambda e: e["started_at"])
    d = rev.req("GET", f"/events/{ev['id']}").json()
    check("detail: reasoning trace names the rules that fired", {"waste_appeared_in_zone", "actor_left_waste_behind"} <= {r["rule"] for r in d["reasoning"]})
    check("detail: weights hash + run provenance present", len(d["model"]["weights_sha256"]) == 64 and d["run"]["id"])
    check("evidence package complete: snapshot + clip", d["evidence_complete"] and sorted(a["kind"] for a in d["evidence"]) == ["clip", "snapshot"])
    check("no file paths in the API response", "snapshot.jpg" not in json.dumps(d) and "clip.mp4" not in json.dumps(d))

    snap = next(a for a in d["evidence"] if a["kind"] == "snapshot"); clip = next(a for a in d["evidence"] if a["kind"] == "clip")
    rs = rev.req("GET", f"/evidence/{snap['id']}")
    check("snapshot served: JPEG, SHA-256 equals recorded hash", rs.ok and rs.content[:2] == b"\xff\xd8" and hashlib.sha256(rs.content).hexdigest() == snap["sha256"])
    rc = rev.req("GET", f"/evidence/{clip['id']}", headers={"Range": "bytes=0-1023"})
    check("clip served in ranges (206), MP4 container", rc.status_code == 206 and rc.content[4:8] == b"ftyp", f"{clip['size_bytes']} bytes")
    with app.app_context(), new_session() as s:
        n_acc = s.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "evidence.accessed"))
        n_inc = s.scalar(select(func.count()).select_from(Incident))
        rep = evidence_service.reconcile(s, evidence_root)
    check("every viewing wrote an evidence.accessed audit row", n_acc >= 2, f"{n_acc} rows")
    check("no incident exists: AI events never become incidents automatically (INV-03)", n_inc == 0, f"{n_inc}")
    check("reconcile: evidence files and metadata agree (INV-13)", rep.ok, f"{rep.checked_metadata} rows / {rep.checked_files} files")

    off = Sess(base); off.login("officer@smartdump.local")
    check("municipal officer has evidence.view -> 200", off.req("GET", f"/evidence/{snap['id']}").status_code == 200)
    check("administrator (no evidence.view) -> 403", admin.req("GET", f"/evidence/{snap['id']}").status_code == 403)
    check("anonymous -> 401", requests.get(f"{base}/api/v1/evidence/{snap['id']}").status_code == 401)
    check("non-reviewer cannot open the queue (403)", off.req("GET", "/events").status_code == 403)
    check("evidence is NOT reachable as a static URL", all(requests.get(f"{base}{u}").status_code == 404 for u in
          ("/static/x.jpg", f"/evidence-store/{d['evidence'][0]['id']}", "/2026/12/14/anything/snapshot.jpg")))
    bad = requests.post(f"{base}/api/v1/ai/events", json={}, headers={"X-Client-Id": os.environ["AI_CLIENT_ID"], "X-Timestamp": str(int(time.time())), "X-Signature": "00"})
    check("bad AI signature -> 401", bad.status_code == 401)

    # tamper with the stored snapshot, expect detection, then restore
    with app.app_context(), new_session() as s:
        from models import EvidenceAsset
        rel = s.get(EvidenceAsset, uuid.UUID(snap["id"])).relative_path
    f = evidence_root / rel
    original = f.read_bytes()
    try:
        f.write_bytes(original[:-1] + bytes([original[-1] ^ 0xFF]))
        t = rev.req("GET", f"/evidence/{snap['id']}")
        check("tampered snapshot is refused with 409 and its bytes are not served", t.status_code == 409 and original[:64] not in t.content)
        with app.app_context(), new_session() as s:
            rep2 = evidence_service.reconcile(s, evidence_root)
        check("reconcile reports the tampered file", rep2.mismatches == [rel])
    finally:
        f.write_bytes(original)
    check("after restoring the file it is served again", rev.req("GET", f"/evidence/{snap['id']}").status_code == 200)

    failed = [c for c in checks if not c[1]]
    print(json.dumps({"passed": len(checks) - len(failed), "failed": [c[0] for c in failed]}, indent=2))
    if args.keep_running and not failed:
        print(f"Backend left running at {base}. UI: cd frontend/ai-review && npm run dev   login reviewer@smartdump.local / {DEMO_PW}")
        threading.Event().wait()
    srv.shutdown()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
