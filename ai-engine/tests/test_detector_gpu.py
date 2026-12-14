"""Real GPU acceptance test: runs YOLO on the sample clip. Skipped when CUDA / weights / clip are missing."""
import pytest

from ai_test_support import ROOT

torch = pytest.importorskip("torch")
WEIGHTS = ROOT / "models/weights/yolov8n.pt"
CLIP = ROOT / "datasets/sample_person_bicycle_car.mp4"
pytestmark = [pytest.mark.gpu,
              pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available"),
              pytest.mark.skipif(not (WEIGHTS.exists() and CLIP.exists()), reason="weights or clip missing")]


def test_pipeline_runs_on_gpu_with_stable_tracks_and_zone_events(tmp_path):
    from smartdump_ai.acquisition.file_source import FileSource
    from smartdump_ai.perception.detector import YoloDetector
    from smartdump_ai.pipeline import run_pipeline
    from smartdump_ai.scene_understanding.zones import load_zones

    det = YoloDetector(WEIGHTS)
    assert det.device.startswith("cuda")
    zones = load_zones(ROOT / "ai-engine/configuration/zones/sample_clip_zone.json")
    events = []
    rec = run_pipeline(FileSource(CLIP), det, zones, max_frames=150, on_zone_event=events.append)
    assert rec.status == "completed" and rec.frames_processed == 150
    assert rec.device.startswith("cuda") and rec.gpu_name
    assert rec.pipeline_fps and rec.pipeline_fps > 5
    assert rec.totals["detections_person"] > 0 and rec.totals["unique_tracks"] >= 1
    assert rec.totals["unique_tracks"] < rec.totals["detections_person"] / 3      # IDs reused over time, not one per detection
    assert events, "expected at least one zone enter/exit event on the sample clip"
