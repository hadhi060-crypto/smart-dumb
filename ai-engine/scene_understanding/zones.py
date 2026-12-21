"""M3 Scene understanding: per-source zone polygons and zone entry / exit events."""
from __future__ import annotations

import datetime
import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from smartdump_ai.tracking.tracker import Track


@dataclass(frozen=True)
class Zone:
    zone_id: str
    name: str
    polygon: tuple[tuple[float, float], ...]   # pixel space
    zone_type: str = "monitoring"

    def contains(self, point: tuple[float, float]) -> bool:
        poly = np.array(self.polygon, dtype=np.float32).reshape(-1, 1, 2)
        return cv2.pointPolygonTest(poly, (float(point[0]), float(point[1])), False) >= 0


@dataclass(frozen=True)
class ZoneEvent:
    kind: str                       # "enter" | "exit"
    track_id: int
    group: str
    zone_id: str
    zone_name: str
    ts: datetime.datetime


def load_zones(path: str | Path) -> list[Zone]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Zone(z["zone_id"], z["name"], tuple(tuple(p) for p in z["polygon"]), z.get("zone_type", "monitoring"))
            for z in raw["zones"]]


class ZoneMonitor:
    """Tracks membership per track and emits enter/exit events (transitions only, never every frame)."""

    def __init__(self, zones: list[Zone]):
        self.zones = zones

    def update(self, tracks: list[Track], ts: datetime.datetime) -> list[ZoneEvent]:
        events: list[ZoneEvent] = []
        for tr in tracks:
            inside = {z.zone_id for z in self.zones if z.contains(tr.center_bottom)}
            for z in self.zones:
                was, now = z.zone_id in tr.zone_ids, z.zone_id in inside
                if now and not was:
                    events.append(ZoneEvent("enter", tr.track_id, tr.group, z.zone_id, z.name, ts))
                elif was and not now:
                    events.append(ZoneEvent("exit", tr.track_id, tr.group, z.zone_id, z.name, ts))
            tr.zone_ids = inside
        return events
