"""Run the REAL pipeline (GPU) over the clips in documentation/testing/eval_manifest.json and report event precision/recall.

Every number is reported WITH its dataset size and conditions, and simulation results are kept apart from real-footage
results (never mix them, never present simulation as real-world accuracy).

Usage: python infrastructure/scripts/evaluate_events.py [--out documentation/testing/event_evaluation.md]
"""
import argparse
import datetime
import hashlib
import json
import platform
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ai-engine")]
from smartdump_ai.acquisition.file_source import FileSource, SimulationSource  # noqa: E402
from smartdump_ai.perception.detector import YoloDetector  # noqa: E402
from smartdump_ai.pipeline import run_pipeline  # noqa: E402
from smartdump_ai.scene_understanding.zones import load_zones  # noqa: E402

T0 = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)


def score(events, expected):
    """TP: expected event matched by one emitted event of the same type inside its window. FP: emitted but unmatched."""
    used, tp = set(), 0
    for exp in expected:
        for i, e in enumerate(events):
            t = (datetime.datetime.fromisoformat(e["started_at"]) - T0).total_seconds()
            if i not in used and e["event_type"] == exp["event_type"] and exp["from_s"] <= t <= exp["to_s"]:
                used.add(i); tp += 1; break
    return tp, len(events) - len(used), len(expected) - tp


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=ROOT / "documentation" / "testing" / "eval_manifest.json")
    ap.add_argument("--out", type=Path, default=ROOT / "documentation" / "testing" / "event_evaluation.md")
    args = ap.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    det = YoloDetector(ROOT / "models" / "weights" / "yolov8n.pt")
    if not det.device.startswith("cuda"):
        print("refusing to evaluate on CPU: results would not match the GPU acceptance path"); return 2
    import torch
    rows, agg = [], {}
    for c in manifest["clips"]:
        path = ROOT / c["clip"]
        if not path.exists():
            print("SKIP (missing):", c["clip"]); continue
        cls = SimulationSource if c["source_type"] == "simulation" else FileSource
        with tempfile.TemporaryDirectory() as td:
            rec = run_pipeline(cls(path, start_time=T0), det, load_zones(ROOT / c["zones"]), evidence_dir=Path(td), log_every=10**9)
        tp, fp, fn = score(rec.events, c["expected"])
        rows.append({**c, "frames": rec.frames_processed, "events": rec.events, "tp": tp, "fp": fp, "fn": fn, "fps": rec.pipeline_fps})
        a = agg.setdefault(c["source_type"], {"clips": 0, "frames": 0, "tp": 0, "fp": 0, "fn": 0})
        a["clips"] += 1; a["frames"] += rec.frames_processed; a["tp"] += tp; a["fp"] += fp; a["fn"] += fn
        print(f"{c['source_type']:15} {c['clip']:45} frames={rec.frames_processed:5} TP={tp} FP={fp} FN={fn}")

    th = (ROOT / "ai-engine" / "configuration" / "thresholds.json").read_bytes()
    L = ["# Event evaluation (generated)", "",
         f"Generated {datetime.datetime.now():%Y-%m-%d %H:%M} by `infrastructure/scripts/evaluate_events.py`.", "",
         "## Setup (read before quoting any number)",
         f"- Hardware: {torch.cuda.get_device_name(0)} (4 GB), {platform.platform()}; model YOLOv8n COCO baseline (weights sha256 `{det.weights_sha256[:16]}...`).",
         f"- Detector score thresholds: person/vehicle >= {det.group_min['person']}, waste >= {det.group_min['waste']} (waste = COCO PROXY classes, no real waste model yet).",
         f"- Event thresholds: `thresholds.json` sha256 `{hashlib.sha256(th).hexdigest()[:12]}` (starting values, NOT tuned on these clips).",
         "- Real-clip labels are ASSUMED (`expected: []`), not human-reviewed frame by frame. The simulation clip is STAGED.",
         "- Tiny dataset. These are smoke-test figures, not an accuracy claim.", "",
         "## Summary by source type (never mixed)", "", "| source_type | clips | frames | TP | FP | FN |", "|---|---|---|---|---|---|"]
    for st, a in agg.items():
        L.append(f"| {st} | {a['clips']} | {a['frames']} | {a['tp']} | {a['fp']} | {a['fn']} |")
    L += ["", "## Per clip", "", "| clip | source_type | frames | conditions | label review | events emitted | TP | FP | FN |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ev = ", ".join(f"{e['event_type']} (score {e['score']})" for e in r["events"]) or "none"
        L.append(f"| `{r['clip']}` | {r['source_type']} | {r['frames']} | {r['conditions']} | {r['label_review']} | {ev} | {r['tp']} | {r['fp']} | {r['fn']} |")
    args.out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
