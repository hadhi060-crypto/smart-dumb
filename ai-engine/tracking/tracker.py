"""M3 Tracking: ByteTrack over Detection objects producing Track objects.

INV-01: a Detection is one frame's observation; a Track is an identity over time with history.
We use Ultralytics' ByteTrack implementation (BoT-SORT is only an evaluated alternative per CLAUDE.md) behind our own
types, so nothing downstream depends on Ultralytics classes.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from types import SimpleNamespace

import numpy as np

from smartdump_ai.perception.detection import Detection


@dataclass
class Track:
    track_id: int
    group: str                                        # person | vehicle | waste
    class_history: list[str] = field(default_factory=list)
    bbox_history: list[tuple[float, float, float, float]] = field(default_factory=list)
    ts_history: list[datetime.datetime] = field(default_factory=list)
    zone_ids: set[str] = field(default_factory=set)   # zones currently containing the track
    first_seen_at: datetime.datetime | None = None
    last_seen_at: datetime.datetime | None = None
    last_score: float = 0.0
    active: bool = True

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        return self.bbox_history[-1]

    @property
    def class_name(self) -> str:
        """Most frequent class over the track's life (stabilises flicker between similar classes)."""
        return max(set(self.class_history), key=self.class_history.count)

    @property
    def center_bottom(self) -> tuple[float, float]:
        x1, _, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, y2)

    def update(self, det: Detection, ts: datetime.datetime, max_history: int = 300) -> None:
        self.class_history.append(det.class_name)
        self.bbox_history.append(det.bbox)
        self.ts_history.append(ts)
        del self.class_history[:-max_history], self.bbox_history[:-max_history], self.ts_history[:-max_history]
        self.first_seen_at = self.first_seen_at or ts
        self.last_seen_at, self.last_score, self.active = ts, det.score, True


class _Boxes:
    """Minimal stand-in for Ultralytics' Boxes: exactly what BYTETracker.update reads."""
    def __init__(self, xyxy: np.ndarray, conf: np.ndarray, cls: np.ndarray):
        self.xyxy, self.conf, self.cls = xyxy, conf, cls
        wh = xyxy[:, 2:4] - xyxy[:, 0:2]
        self.xywh = np.concatenate([xyxy[:, 0:2] + wh / 2, wh], axis=1) if len(xyxy) else np.zeros((0, 4))

    def __len__(self):
        return len(self.conf)

    def __getitem__(self, idx):
        return _Boxes(self.xyxy[idx], self.conf[idx], self.cls[idx])


class ByteTrackTracker:
    # NB: the detector already applies per-group score thresholds, so the tracker accepts everything it is given.
    def __init__(self, frame_rate: float = 30.0, *, track_high_thresh=0.10, track_low_thresh=0.05,
                 new_track_thresh=0.10, track_buffer=30, match_thresh=0.8):
        from ultralytics.trackers.byte_tracker import BYTETracker
        args = SimpleNamespace(track_high_thresh=track_high_thresh, track_low_thresh=track_low_thresh,
                               new_track_thresh=new_track_thresh, track_buffer=track_buffer,
                               match_thresh=match_thresh, fuse_score=True)
        self._bt = BYTETracker(args, frame_rate=int(round(frame_rate)))
        self.tracks: dict[int, Track] = {}
        self._groups = ["person", "vehicle", "waste"]

    def update(self, detections: list[Detection], ts: datetime.datetime, image: np.ndarray) -> list[Track]:
        """Feed one frame's detections; return the tracks that were matched THIS frame."""
        if detections:
            xyxy = np.array([d.bbox for d in detections], dtype=np.float32)
            conf = np.array([d.score for d in detections], dtype=np.float32)
            cls = np.array([self._groups.index(d.group) for d in detections], dtype=np.float32)
        else:
            xyxy, conf, cls = (np.zeros((0, 4), np.float32), np.zeros(0, np.float32), np.zeros(0, np.float32))
        out = self._bt.update(_Boxes(xyxy, conf, cls), image)   # rows: x1,y1,x2,y2,id,score,cls,det_idx
        seen: list[Track] = []
        for row in out:
            tid, det_idx = int(row[4]), int(row[7])
            det = detections[det_idx]
            tr = self.tracks.get(tid) or self.tracks.setdefault(tid, Track(tid, det.group))
            tr.update(det, ts)
            seen.append(tr)
        seen_ids = {t.track_id for t in seen}
        for t in self.tracks.values():
            if t.track_id not in seen_ids:
                t.active = False
        return seen
