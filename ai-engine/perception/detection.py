"""M2 output type. A Detection is a single-frame observation; it is NOT a track (INV-01)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Detection:
    bbox: tuple[float, float, float, float]   # x1, y1, x2, y2 in pixels
    score: float                              # model score, NOT a calibrated probability (INV-06)
    class_name: str                           # raw model class, e.g. "car"
    group: str                                # pipeline group: person | vehicle | waste

    @property
    def center_bottom(self) -> tuple[float, float]:
        """Ground-contact point used for zone membership."""
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, y2)
