"""M1 Video Acquisition: one VideoSource interface for file, simulation (and, in Phase 7, RTSP)."""
from __future__ import annotations

import datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator
import uuid

import numpy as np

SOURCE_TYPES = ("live_camera", "recorded_video", "simulation")  # INV-12


@dataclass(frozen=True)
class SourceMeta:
    source_id: uuid.UUID
    source_type: str            # live_camera | recorded_video | simulation  (INV-12)
    name: str
    fps: float                  # native fps of the media
    width: int
    height: int

    def __post_init__(self):
        if self.source_type not in SOURCE_TYPES:
            raise ValueError(f"source_type must be one of {SOURCE_TYPES}, got {self.source_type!r}")


@dataclass(frozen=True)
class Frame:
    image: np.ndarray                    # BGR, HxWx3
    capture_ts: datetime.datetime        # tz-aware UTC. FRAME CAPTURE time, not processing time
    index: int                           # native frame index in the source
    meta: SourceMeta


class VideoSource(ABC):
    """Yields (frame, capture_ts, meta) as `Frame` objects, with optional sampling."""

    meta: SourceMeta

    @abstractmethod
    def open(self) -> SourceMeta: ...

    @abstractmethod
    def frames(self) -> Iterator[Frame]: ...

    @abstractmethod
    def close(self) -> None: ...

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()
