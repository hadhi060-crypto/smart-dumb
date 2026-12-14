"""Per-zone bookkeeping shared by all event state machines: who has been in the zone, since when, and where."""
from __future__ import annotations

import datetime
import math
from dataclasses import dataclass

from smartdump_ai.event_intelligence.thresholds import Thresholds
from smartdump_ai.scene_understanding.zones import Zone
from smartdump_ai.tracking.tracker import Track

ACTORS = ("person", "vehicle")
BBox = tuple[float, float, float, float]


def secs(a: datetime.datetime, b: datetime.datetime) -> float:
    return (a - b).total_seconds()


def iou(a: BBox, b: BBox) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def point_to_bbox(pt: tuple[float, float], b: BBox) -> float:
    """Pixel distance from a point to a box (0 if inside)."""
    dx = max(b[0] - pt[0], 0.0, pt[0] - b[2])
    dy = max(b[1] - pt[1], 0.0, pt[1] - b[3])
    return math.hypot(dx, dy)


def ground_point(b: BBox) -> tuple[float, float]:
    return ((b[0] + b[2]) / 2.0, b[3])


def bbox_at(track: Track, ts: datetime.datetime) -> BBox:
    """The track's box at the sample closest in time to `ts`."""
    i = min(range(len(track.ts_history)), key=lambda k: abs(secs(track.ts_history[k], ts)))
    return track.bbox_history[i]


def actor_distance(actor: Track, ts: datetime.datetime, waste_bbox: BBox) -> float:
    return point_to_bbox(ground_point(bbox_at(actor, ts)), waste_bbox)


@dataclass
class Presence:
    track_id: int
    group: str
    class_name: str
    first_in: datetime.datetime            # first time inside this zone (inherited across an ID switch)
    last_in: datetime.datetime
    bbox: BBox
    born_inside: bool                      # track was first detected inside the zone (not carried in from outside)
    appeared: bool                         # NOT already there during the run's warm-up (i.e. genuinely new)
    inside_now: bool = True
    visible_now: bool = True
    stationary: bool = False
    was_stationary_last: bool = False
    superseded: bool = False               # replaced by a newer track of the same object (ID switch)
    inherited_from: int | None = None


class ZoneState:
    def __init__(self, zone: Zone, th: Thresholds):
        self.zone, self.th = zone, th
        self.presence: dict[int, Presence] = {}
        self.run_start: datetime.datetime | None = None

    # -- helpers ---------------------------------------------------------
    def _stationary(self, t: Track, ts: datetime.datetime) -> bool:
        """Settled = centre moved <= stationary_px over the last persist_s (needs that much history)."""
        idx = [i for i, x in enumerate(t.ts_history) if secs(ts, x) <= self.th.persist_s]
        if not idx or secs(ts, t.ts_history[idx[0]]) < self.th.persist_s * 0.8:
            return False
        cx = [(t.bbox_history[i][0] + t.bbox_history[i][2]) / 2 for i in idx]
        cy = [(t.bbox_history[i][1] + t.bbox_history[i][3]) / 2 for i in idx]
        return math.hypot(max(cx) - min(cx), max(cy) - min(cy)) <= self.th.stationary_px

    def _inherit(self, new: Presence, ts: datetime.datetime) -> None:
        for q in self.presence.values():
            if q.group == "waste" and q.track_id != new.track_id and not q.superseded and not q.visible_now \
                    and secs(ts, q.last_in) <= self.th.reid_gap_s and iou(q.bbox, new.bbox) > 0.3:
                new.first_in, new.appeared, new.born_inside, new.inherited_from = q.first_in, q.appeared, q.born_inside, q.track_id
                q.superseded = True
                return

    # -- per frame -------------------------------------------------------
    def update(self, ts: datetime.datetime, tracks: dict[int, Track]) -> None:
        if self.run_start is None:
            self.run_start = ts
        zid = self.zone.zone_id
        for tid, t in tracks.items():
            visible = t.last_seen_at == ts
            inside = visible and zid in t.zone_ids
            p = self.presence.get(tid)
            if p is not None:
                p.visible_now = visible
            if inside:
                if p is None:
                    born_inside = secs(ts, t.first_seen_at) <= 1.5
                    appeared = secs(t.first_seen_at, self.run_start) > self.th.warmup_s
                    p = Presence(tid, t.group, t.class_name, ts, ts, t.bbox, born_inside, appeared)
                    self.presence[tid] = p
                    if t.group == "waste":
                        self._inherit(p, ts)
                p.last_in, p.bbox, p.inside_now, p.class_name = ts, t.bbox, True, t.class_name
                if t.group == "waste":
                    p.stationary = self._stationary(t, ts)
                    p.was_stationary_last = p.stationary
            elif p is not None:
                p.inside_now = False
                if visible:
                    p.bbox = t.bbox

    def waste(self):
        return [p for p in self.presence.values() if p.group == "waste" and not p.superseded]
