"""Helpers to talk to the ingestion API the way the AI engine does."""
import copy
import json
import time
import uuid

from security.hmac_auth import expected_signature

CLIENT_ID, SECRET = "ai-engine-test", "test-ai-secret"
SRC_ID = "11111111-1111-4111-8111-111111111111"
APP_CFG = {"AI_CLIENT_ID": CLIENT_ID, "AI_CLIENT_SECRET": SECRET}


def signed(http, path, body, *, ts=None, secret=SECRET, client_id=CLIENT_ID, raw=None):
    data = raw if raw is not None else json.dumps(body).encode()
    ts = str(int(time.time())) if ts is None else str(ts)
    sig = expected_signature(secret, "POST", path, ts, data)
    return http.post(path, data=data, headers={"Content-Type": "application/json", "X-Client-Id": client_id,
                                               "X-Timestamp": ts, "X-Signature": sig})


def event_payload(run_id, model_id, source_id=SRC_ID, source_type="recorded_video", **chg):
    p = {"schema_version": "1.0", "idempotency_key": str(uuid.uuid4()), "source_id": source_id,
         "source_type": source_type, "processing_run_id": run_id, "model_id": model_id,
         "event_type": "suspected_dumping", "started_at": "2026-12-14T10:15:30Z", "ended_at": None, "zone_id": None,
         "score": 0.72, "reasoning": [{"rule": "r1", "detail": "d"}], "track_refs": [],
         "evidence": [], "evidence_complete": False}
    p.update(chg)
    return p


def bootstrap(app, admin_client, source_type="recorded_video"):
    """Admin registers the source; AI registers model + run. Returns (model_id, run_id)."""
    r = admin_client.post("/api/v1/monitoring/sources", {"id": SRC_ID, "name": "clip.mp4", "source_type": source_type})
    assert r.status_code == 201, r.get_json()
    http = app.test_client()
    m = signed(http, "/api/v1/ai/models", {"name": "yolov8n", "version": "8.3", "weights_sha256": "a" * 64})
    assert m.status_code == 201, m.get_json()
    model_id = m.get_json()["id"]
    run_id = str(uuid.uuid4())
    r = signed(http, "/api/v1/ai/runs", {"id": run_id, "source_id": SRC_ID, "model_id": model_id,
                                          "source_type": source_type, "started_at": "2026-12-14T10:00:00Z"})
    assert r.status_code == 201, r.get_json()
    return model_id, run_id
