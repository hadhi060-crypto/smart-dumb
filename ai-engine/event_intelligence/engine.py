"""EventEngine: runs every state machine for every zone, once per frame. Tracks in -> EventCandidates out (INV-02)."""
from __future__ import annotations

import datetime

from smartdump_ai.event_intelligence.machines import MACHINES, Ctx
from smartdump_ai.event_intelligence.thresholds import ThresholdConfig
from smartdump_ai.event_intelligence.candidate import EventCandidate
from smartdump_ai.event_intelligence.zone_state import ZoneState
from smartdump_ai.scene_understanding.zones import Zone
from smartdump_ai.tracking.tracker import Track


class EventEngine:
    def __init__(self, zones: list[Zone], run_id: str, source_id: str | None = None, config: ThresholdConfig | None = None):
        self.run_id = run_id
        cfg = config or ThresholdConfig()
        self._zones = []
        for z in zones:
            th = cfg.for_zone(source_id, z.zone_id)
            self._zones.append((ZoneState(z, th), [m() for m in MACHINES], th))

    def update(self, ts: datetime.datetime, tracks: dict[int, Track]) -> list[EventCandidate]:
        out: list[EventCandidate] = []
        for state, machines, th in self._zones:
            state.update(ts, tracks)
            ctx = Ctx(ts, tracks, state, th, self.run_id)
            for m in machines:
                out.extend(m.update(ctx))
        return out
