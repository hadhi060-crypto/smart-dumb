"""M2 Visual Perception: YOLO wrapper returning typed Detection objects (person / vehicle / waste)."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import deque
from pathlib import Path

import numpy as np

from .detection import Detection

log = logging.getLogger("smartdump.perception")
DEFAULT_CLASSES = Path(__file__).resolve().parents[1] / "configuration" / "classes_coco_baseline.json"


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_class_groups(path: str | Path = DEFAULT_CLASSES) -> dict[str, str]:
    """Return {raw_class_name: group}. Keys starting with '_' are comments."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {cls: group for group, names in raw.items() if not group.startswith("_") for cls in names}


class YoloDetector:
    def __init__(self, weights: str | Path, *, device: str | None = None, conf: float = 0.25,
                 imgsz: int = 640, class_groups: dict[str, str] | None = None, half: bool | None = None,
                 waste_conf: float | None = 0.10):
        import torch
        from ultralytics import YOLO

        self.weights = Path(weights)
        self.weights_sha256 = sha256_file(self.weights)           # logged per processing run
        self.device = device or ("cuda:0" if torch.cuda.is_available() else "cpu")
        # Per-group minimum score. Small/rare objects (waste) score lower than people/vehicles on a general model, so they get a
        # lower bar. This is a PER-CAMERA calibration knob and trades recall for false positives; see the evaluation report.
        self.group_min = {"person": conf, "vehicle": conf, "waste": waste_conf if waste_conf is not None else conf}
        self.conf, self.imgsz = min(self.group_min.values()), imgsz
        self.half = (self.device.startswith("cuda") if half is None else half)
        self.class_groups = class_groups if class_groups is not None else load_class_groups()
        self.model = YOLO(str(self.weights))
        self._times: deque[float] = deque(maxlen=60)
        if self.device.startswith("cuda"):
            log.info("YOLO on %s (%s)", self.device, torch.cuda.get_device_name(0))
        else:
            log.warning("YOLO running on CPU - this is NOT the GPU acceptance path")

    def detect(self, image: np.ndarray) -> list[Detection]:
        t0 = time.perf_counter()
        res = self.model.predict(image, conf=self.conf, imgsz=self.imgsz, device=self.device,
                                 half=self.half, verbose=False)[0]
        self._times.append(time.perf_counter() - t0)
        names = res.names
        out: list[Detection] = []
        for box in res.boxes:
            cls_name = names[int(box.cls)]
            group = self.class_groups.get(cls_name)
            if group is None:                      # class not part of the pipeline's vocabulary
                continue
            if float(box.conf) < self.group_min[group]:
                continue
            x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
            out.append(Detection((x1, y1, x2, y2), float(box.conf), cls_name, group))
        return out

    @property
    def inference_fps(self) -> float:
        """Rolling inference-only FPS (excludes capture, tracking and drawing)."""
        return (len(self._times) / sum(self._times)) if self._times else 0.0
