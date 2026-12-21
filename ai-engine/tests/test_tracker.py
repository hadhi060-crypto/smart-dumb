import numpy as np
import pytest

from smartdump_ai.perception.detection import Detection
from smartdump_ai.tracking.tracker import ByteTrackTracker, Track
from ai_test_support import T0

pytest.importorskip("ultralytics")
IMG = np.zeros((480, 640, 3), np.uint8)


def det(x, y, group="person", cls="person", score=0.9, w=40, h=100):
    return Detection((x, y, x + w, y + h), score, cls, group)


def run(frames_of_dets, fps=30):
    tr = ByteTrackTracker(frame_rate=fps)
    ids_per_frame = []
    for dets in frames_of_dets:
        ids_per_frame.append([t.track_id for t in tr.update(dets, T0, IMG)])
    return tr, ids_per_frame


def test_detection_is_not_a_track():
    assert not isinstance(det(1, 1), Track)
    assert not hasattr(det(1, 1), "bbox_history")


def test_single_object_keeps_one_stable_id():
    tr, ids = run([[det(100 + 3 * i, 200)] for i in range(40)])
    flat = {i for frame in ids for i in frame}
    assert len(flat) == 1
    track = tr.tracks[flat.pop()]
    assert len(track.bbox_history) >= 35 and track.group == "person"


def test_two_objects_get_distinct_stable_ids():
    frames = [[det(50 + 3 * i, 100), det(500 - 3 * i, 300, "vehicle", "car", w=120, h=60)] for i in range(40)]
    tr, ids = run(frames)
    assert len({i for f in ids for i in f}) == 2
    assert {t.group for t in tr.tracks.values()} == {"person", "vehicle"}


def test_track_survives_short_missed_detection():
    frames = [[det(100 + 3 * i, 200)] for i in range(15)] + [[]] * 3 + [[det(100 + 3 * i, 200)] for i in range(18, 40)]
    _, ids = run(frames)
    assert len({i for f in ids for i in f}) == 1


def test_track_class_is_most_frequent_class():
    t = Track(1, "vehicle")
    for c in ["car", "car", "truck", "car"]:
        t.update(det(0, 0, "vehicle", c), T0)
    assert t.class_name == "car" and len(t.class_history) == 4
