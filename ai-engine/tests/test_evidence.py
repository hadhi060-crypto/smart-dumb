import datetime
import hashlib

import cv2
import numpy as np
import pytest

from smartdump_ai.event_intelligence.candidate import EventCandidate
from smartdump_ai.evidence import package as pkg
from smartdump_ai.evidence.package import EvidenceCollector
from ai_test_support import T0

pytest.importorskip("imageio_ffmpeg")
FPS = 10


def frame(i):
    img = np.zeros((90, 160, 3), np.uint8)
    cv2.putText(img, str(i), (10, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
    return img


def cand(at_s=0.0):
    return EventCandidate("suspected_dumping", T0 + datetime.timedelta(seconds=at_s), 0.5, [{"rule": "r", "detail": "d"}])


def drive(col, n, event_at=None, ev=None):
    out = []
    for i in range(n):
        ts = T0 + datetime.timedelta(seconds=i / FPS)
        out += col.on_frame(ts, frame(i))
        if event_at is not None and i == event_at:
            col.request(ev, ts)
    return out


def test_package_has_snapshot_and_playable_h264_clip_with_correct_hashes(tmp_path):
    col = EvidenceCollector(tmp_path, FPS, pre_s=2, post_s=2)
    ev = cand(3.0)
    done = drive(col, 80, event_at=30, ev=ev)
    assert len(done) == 1 and done[0].complete and done[0].errors == []
    meta = {e["kind"]: e for e in done[0].evidence}
    assert set(meta) == {"snapshot", "clip"}
    for e in meta.values():
        f = tmp_path / e["path"]
        data = f.read_bytes()
        assert hashlib.sha256(data).hexdigest() == e["sha256"] and len(data) == e["bytes"] > 0
        assert not e["path"].startswith(("/", "\\")) and ":" not in e["path"]
    cap = cv2.VideoCapture(str(tmp_path / meta["clip"]["path"]))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); cap.release()
    assert 35 <= n <= 45                                   # ~2s pre-roll + ~2s post-roll at 10 fps
    assert (tmp_path / meta["clip"]["path"]).read_bytes()[4:8] == b"ftyp"      # real MP4 container
    snap = cv2.imdecode(np.frombuffer((tmp_path / meta["snapshot"]["path"]).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    assert snap.shape == (90, 160, 3)


def test_metadata_validates_against_the_evidence_contract(tmp_path):
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "backend"))
    from integrations import contracts
    col = EvidenceCollector(tmp_path, FPS, pre_s=1, post_s=1)
    done = drive(col, 40, event_at=15, ev=cand(1.5))
    for e in done[0].evidence:
        assert contracts.errors("evidence_metadata", e) == []


def test_clip_failure_marks_incomplete_but_keeps_the_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(pkg, "encode_h264", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ffmpeg exploded")))
    col = EvidenceCollector(tmp_path, FPS, pre_s=1, post_s=1)
    done = drive(col, 40, event_at=15, ev=cand(1.5))
    assert done[0].complete is False and [e["kind"] for e in done[0].evidence] == ["snapshot"]
    assert any("clip" in x for x in done[0].errors)


def test_unwritable_root_never_claims_evidence(tmp_path):
    blocker = tmp_path / "file-not-dir"; blocker.write_bytes(b"x")
    col = EvidenceCollector(blocker / "sub", FPS, pre_s=1, post_s=1)       # cannot mkdir under a file
    done = drive(col, 40, event_at=15, ev=cand(1.5))
    assert done[0].complete is False and done[0].evidence == []


def test_no_root_configured_is_incomplete(tmp_path):
    col = EvidenceCollector(None, FPS, pre_s=1, post_s=1)
    done = drive(col, 40, event_at=15, ev=cand(1.5))
    assert done[0].complete is False and done[0].evidence == []


def test_flush_at_end_of_stream_still_writes_a_truncated_clip(tmp_path):
    col = EvidenceCollector(tmp_path, FPS, pre_s=1, post_s=10)             # post-roll longer than the video
    drive(col, 30, event_at=25, ev=cand(2.5))
    assert col.pending                                                      # not finished yet
    done = col.flush()
    assert len(done) == 1 and done[0].complete and len(done[0].evidence) == 2


def test_ring_buffer_is_bounded(tmp_path):
    col = EvidenceCollector(tmp_path, FPS, pre_s=1, post_s=1)
    drive(col, 500)
    assert len(col.ring.q) == 10                                            # 1s * 10fps, memory stays flat
