"""Per-source / per-zone thresholds for the event state machines (configurable, never hard-coded in the rules)."""
from __future__ import annotations

import json
from dataclasses import dataclass, fields, replace
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "configuration" / "thresholds.json"


@dataclass(frozen=True)
class Thresholds:
    # shared
    persist_s: float = 3.0               # a waste track must be present this long to count as "stable"
    stationary_px: float = 40.0          # max centre movement over `persist_s` for an object to count as "settled"
    proximity_px: float = 150.0          # an actor is "near" waste when its ground point is within this many pixels
    warmup_s: float = 2.0                # waste already present in the first N seconds of a run is "pre-existing"
    reid_gap_s: float = 10.0             # a "new" waste track overlapping a recently lost one is the same object (ID switch)
    # suspected_dumping
    link_tolerance_s: float = 1.5        # an actor must be in the zone within this many seconds of the waste appearing
    actor_leave_within_s: float = 30.0   # ...and must leave within this window after the waste became stable
    # unattended_waste
    unattended_after_s: float = 60.0
    no_actor_within_s: float = 30.0
    # accumulation
    accumulation_min_items: int = 3
    accumulation_hold_s: float = 10.0
    # removal_observed
    removal_min_persist_s: float = 10.0
    removal_lost_after_s: float = 3.0
    removal_actor_within_s: float = 5.0
    removal_confirm_s: float = 5.0


class ThresholdConfig:
    def __init__(self, default: Thresholds = Thresholds(), overrides: list[dict] | None = None):
        self.default, self.overrides = default, overrides or []

    @classmethod
    def load(cls, path: str | Path = DEFAULT_PATH) -> "ThresholdConfig":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        names = {f.name for f in fields(Thresholds)}
        unknown = (set(raw.get("default", {})) | {k for o in raw.get("overrides", []) for k in o}) - names - {"source_id", "zone_id", "_note"}
        if unknown:
            raise ValueError(f"unknown threshold(s) in {path}: {sorted(unknown)}")
        return cls(replace(Thresholds(), **{k: v for k, v in raw.get("default", {}).items() if k in names}), raw.get("overrides", []))

    def for_zone(self, source_id: str | None, zone_id: str) -> Thresholds:
        th = self.default
        for o in self.overrides:                       # later overrides win; both keys must match when both are given
            if o.get("zone_id", zone_id) == zone_id and o.get("source_id", source_id) == source_id:
                th = replace(th, **{k: v for k, v in o.items() if k not in ("source_id", "zone_id", "_note")})
        return th
