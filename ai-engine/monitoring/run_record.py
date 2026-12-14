"""Processing-run metadata (M8): which weights, which source, when, and how fast. Saved as JSON per run."""
from __future__ import annotations

import datetime
import json
import platform
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

RUNS_DIR = Path(__file__).resolve().parents[1] / "runs"


@dataclass
class ProcessingRunRecord:
    run_id: str
    source_id: str
    source_type: str                 # live_camera | recorded_video | simulation (INV-12)
    source_name: str
    weights_path: str
    weights_sha256: str
    device: str
    gpu_name: str | None
    started_at: str
    ended_at: str | None = None
    status: str = "running"
    frames_read: int = 0
    frames_processed: int = 0
    pipeline_fps: float | None = None       # end-to-end, measured
    inference_fps: float | None = None      # detector only, measured
    totals: dict = field(default_factory=dict)
    events: list = field(default_factory=list)      # summaries of events this run produced (for false-positive review)
    host: str = field(default_factory=platform.node)

    @staticmethod
    def new(source_meta, detector) -> "ProcessingRunRecord":
        gpu = None
        if detector.device.startswith("cuda"):
            import torch
            gpu = torch.cuda.get_device_name(0)
        return ProcessingRunRecord(
            run_id=str(uuid.uuid4()), source_id=str(source_meta.source_id), source_type=source_meta.source_type,
            source_name=source_meta.name, weights_path=str(detector.weights), weights_sha256=detector.weights_sha256,
            device=detector.device, gpu_name=gpu,
            started_at=datetime.datetime.now(datetime.timezone.utc).isoformat())

    def finish(self, status: str = "completed") -> None:
        self.status = status
        self.ended_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

    def save(self, directory: Path = RUNS_DIR) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.run_id}.json"
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return path
