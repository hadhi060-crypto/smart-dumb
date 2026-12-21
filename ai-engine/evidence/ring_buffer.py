"""Pre-event ring buffer. Frames are kept JPEG-compressed so a few seconds of 25 fps video costs megabytes, not gigabytes."""
from __future__ import annotations

import datetime
from collections import deque

import cv2
import numpy as np


class FrameRing:
    def __init__(self, seconds: float, fps: float, jpeg_quality: int = 85):
        self.q: deque[tuple[datetime.datetime, bytes]] = deque(maxlen=max(1, int(round(seconds * fps))))
        self.quality = jpeg_quality

    def push(self, ts: datetime.datetime, image: np.ndarray) -> bytes:
        ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, self.quality])
        if not ok:
            raise ValueError("JPEG encode failed")
        data = buf.tobytes()
        self.q.append((ts, data))
        return data

    def snapshot(self) -> list[tuple[datetime.datetime, bytes]]:
        return list(self.q)
