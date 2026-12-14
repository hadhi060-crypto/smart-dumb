"""FileSource (recorded video) and SimulationSource (clearly-labelled simulation video).

Both read a real video file and feed the SAME pipeline as every other source; the only difference is the
`source_type` label they carry (INV-12) so a simulation can never be mistaken for a real installation.

capture_ts for a file = start_time + frame_index / native_fps. `start_time` defaults to "now" at open(); pass the
real recording start if known. This is a media timeline, NOT a wall clock measured at capture.
"""
from __future__ import annotations

import datetime
import uuid
from pathlib import Path
from typing import Iterator

import cv2

from .base import Frame, SourceMeta, VideoSource


class FileSource(VideoSource):
    SOURCE_TYPE = "recorded_video"

    def __init__(self, path: str | Path, *, source_id: uuid.UUID | None = None, name: str | None = None,
                 sample_every: int = 1, start_time: datetime.datetime | None = None):
        if sample_every < 1:
            raise ValueError("sample_every must be >= 1")
        self.path = Path(path)
        self.source_id = source_id or uuid.uuid5(uuid.NAMESPACE_URL, f"file:{self.path.resolve()}")
        self.name = name or self.path.name
        self.sample_every = sample_every
        self.start_time = start_time
        self._cap: cv2.VideoCapture | None = None

    def open(self) -> SourceMeta:
        if not self.path.exists():
            raise FileNotFoundError(self.path)
        cap = cv2.VideoCapture(str(self.path))
        if not cap.isOpened():
            raise OSError(f"Cannot open video: {self.path}")
        self._cap = cap
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        self.meta = SourceMeta(self.source_id, self.SOURCE_TYPE, self.name, float(fps),
                               int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        if self.start_time is None:
            self.start_time = datetime.datetime.now(datetime.timezone.utc)
        return self.meta

    def frames(self) -> Iterator[Frame]:
        assert self._cap is not None, "call open() first (or use `with`)"
        idx = 0
        while True:
            ok, image = self._cap.read()
            if not ok:
                return
            if idx % self.sample_every == 0:
                ts = self.start_time + datetime.timedelta(seconds=idx / self.meta.fps)
                yield Frame(image, ts, idx, self.meta)
            idx += 1

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


class SimulationSource(FileSource):
    """Staged / simulated footage. ALWAYS labelled `simulation` and never presented as a real installation."""
    SOURCE_TYPE = "simulation"
