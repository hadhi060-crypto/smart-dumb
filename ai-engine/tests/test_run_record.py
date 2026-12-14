import json
from types import SimpleNamespace
import uuid

from smartdump_ai.monitoring.run_record import ProcessingRunRecord
from smartdump_ai.perception.detector import load_class_groups, sha256_file


def test_run_record_saved_with_weights_hash_and_source_type(tmp_path):
    w = tmp_path / "w.pt"; w.write_bytes(b"weights")
    meta = SimpleNamespace(source_id=uuid.uuid4(), source_type="simulation", name="clip.mp4")
    det = SimpleNamespace(device="cpu", weights=w, weights_sha256=sha256_file(w))
    rec = ProcessingRunRecord.new(meta, det)
    rec.frames_processed = 5
    rec.finish()
    saved = json.loads(rec.save(tmp_path).read_text())
    assert saved["source_type"] == "simulation" and saved["status"] == "completed"
    assert len(saved["weights_sha256"]) == 64 and saved["started_at"] and saved["ended_at"]


def test_class_groups_load_and_ignore_comment_keys():
    g = load_class_groups()
    assert g["person"] == "person" and g["car"] == "vehicle" and "_note" not in g
