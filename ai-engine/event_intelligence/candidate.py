"""M4 output type. An EventCandidate comes ONLY from an M4 state machine / rule (INV-02: a track is not an event)."""
from __future__ import annotations

import datetime
import uuid
from dataclasses import dataclass, field


@dataclass
class EventCandidate:
    event_type: str                      # suspected_dumping | unattended_waste | accumulation | removal_observed
    started_at: datetime.datetime        # FRAME CAPTURE time (UTC)
    score: float                         # model/rule score in [0,1] - NOT a calibrated probability (INV-06)
    reasoning: list[dict]                # [{"rule": ..., "detail": ...}]
    ended_at: datetime.datetime | None = None
    zone_id: str | None = None
    track_refs: list[str] = field(default_factory=list)
    idempotency_key: str = field(default_factory=lambda: str(uuid.uuid4()))
