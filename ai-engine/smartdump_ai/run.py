"""CLI:  python -m smartdump_ai.run --video <path> [--show] [--zones zones.json] [--source-type recorded_video|simulation]

Run from the ai-engine/ folder (or with ai-engine on PYTHONPATH).
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from smartdump_ai.acquisition.file_source import FileSource, SimulationSource
from smartdump_ai.perception.detector import YoloDetector
from smartdump_ai.pipeline import run_pipeline
from smartdump_ai.scene_understanding.zones import load_zones

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="smartdump_ai.run", description=__doc__)
    ap.add_argument("--video", required=True, type=Path, help="video file to process")
    ap.add_argument("--source-type", choices=["recorded_video", "simulation"], default="recorded_video",
                    help="label carried through the whole pipeline (INV-12). Use 'simulation' for staged footage.")
    ap.add_argument("--weights", type=Path, default=ROOT / "models" / "weights" / "yolov8n.pt")
    ap.add_argument("--zones", type=Path, help="zone JSON (pixel-space polygons)")
    ap.add_argument("--device", default=None, help="cuda:0 | cpu (default: cuda if available)")
    ap.add_argument("--conf", type=float, default=0.25, help="min score for person/vehicle")
    ap.add_argument("--waste-conf", type=float, default=0.10, help="min score for the waste group (calibrate per camera)")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--sample-every", type=int, default=1, help="process every Nth frame")
    ap.add_argument("--max-frames", type=int)
    ap.add_argument("--show", action="store_true", help="live preview window (q/Esc to stop)")
    ap.add_argument("--save-video", type=Path, help="write annotated video here")
    ap.add_argument("--backend-url", help="send results to the backend (e.g. http://localhost:5000). Needs AI_CLIENT_ID/AI_CLIENT_SECRET in .env")
    ap.add_argument("--outbox", type=Path, default=ROOT / "ai-engine" / "runs" / "outbox.sqlite")
    ap.add_argument("--evidence-dir", type=Path, default=None, help="restricted evidence directory (default: EVIDENCE_DIR from .env, else ./evidence-store)")
    ap.add_argument("--thresholds", type=Path, default=None, help="thresholds JSON (default ai-engine/configuration/thresholds.json)")
    ap.add_argument("--require-gpu", action="store_true", help="exit with an error if CUDA is unavailable")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    detector = YoloDetector(args.weights, device=args.device, conf=args.conf, imgsz=args.imgsz, waste_conf=args.waste_conf)
    if args.require_gpu and not detector.device.startswith("cuda"):
        print("ERROR: --require-gpu given but CUDA is not available", file=sys.stderr)
        return 2
    cls = SimulationSource if args.source_type == "simulation" else FileSource
    source = cls(args.video, sample_every=args.sample_every)
    zones = load_zones(args.zones) if args.zones else []
    import os
    from dotenv import load_dotenv
    from smartdump_ai.event_intelligence.thresholds import ThresholdConfig
    load_dotenv(ROOT / ".env")
    evidence_dir = args.evidence_dir or Path(os.environ.get("EVIDENCE_DIR", ROOT / "evidence-store"))
    thresholds = ThresholdConfig.load(args.thresholds) if args.thresholds else ThresholdConfig.load()
    sink = sender = None
    if args.backend_url:
        from smartdump_ai.integrations.backend_client import BackendClient
        from smartdump_ai.integrations.backend_sink import BackendSink
        from smartdump_ai.outbox.sender import OutboxSender
        from smartdump_ai.outbox.store import Outbox
        client = BackendClient(args.backend_url, os.environ["AI_CLIENT_ID"], os.environ["AI_CLIENT_SECRET"])
        outbox = Outbox(args.outbox)
        sink, sender = BackendSink(outbox), OutboxSender(outbox, client)
        sender.start()
    rec = run_pipeline(source, detector, zones, show=args.show, save_video=args.save_video,
                       max_frames=args.max_frames, sink=sink, evidence_dir=evidence_dir, thresholds=thresholds)
    if sender:
        ok = sender.drain(timeout=30)
        sender.stop()
        print(f"outbox: {outbox.counts()} ({'fully delivered' if ok else 'backend unreachable - messages stay queued for the next run'})")
    return 0 if rec.status in ("completed", "interrupted") else 1


if __name__ == "__main__":
    sys.exit(main())
