"""Build a STAGED "person leaves a bottle behind" clip from real pixels, for simulation-labelled test runs.

  background : a real clip of people walking          (default datasets/one-by-one-person-detection.mp4)
  object     : a real bottle cut out of another clip   (default datasets/bottle-detection.mp4)
The bottle is pasted at a walking person's feet from the moment of the staged "drop" and stays there. Everything made
from this clip MUST be run with --source-type simulation and reported as a SIMULATION result - never as real footage
and never as evidence about real-world accuracy.

Usage: python infrastructure/scripts/make_simulation_clip.py [--out datasets/sim_bottle_drop.mp4]
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ai-engine")]
from smartdump_ai.acquisition.file_source import FileSource  # noqa: E402
from smartdump_ai.perception.detector import YoloDetector  # noqa: E402
from smartdump_ai.tracking.tracker import ByteTrackTracker  # noqa: E402


def best_bottle(det, path: Path):
    cap, best, i = cv2.VideoCapture(str(path)), None, 0
    while True:
        ok, im = cap.read()
        if not ok:
            break
        if i % 10 == 0:
            for d in det.detect(im):
                if d.class_name == "bottle" and (best is None or d.score > best[0]):
                    best = (d.score, im.copy(), d.bbox)
        i += 1
    cap.release()
    score, im, (x1, y1, x2, y2) = best
    return im[int(y1):int(y2), int(x1):int(x2)].copy(), score


def person_track(det, bg: Path):
    """Return (frame_index -> bbox) of the longest-lived person track."""
    tr, history = ByteTrackTracker(frame_rate=10), {}
    with FileSource(bg) as src:
        for f in src.frames():
            for t in tr.update(det.detect(f.image), f.capture_ts, f.image):
                if t.group == "person":
                    history.setdefault(t.track_id, {})[f.index] = t.bbox
    tid = max(history, key=lambda k: len(history[k]))
    return history[tid]


def paste(frame, obj, foot_x, foot_y, height):
    h = int(height); w = max(4, int(obj.shape[1] * h / obj.shape[0]))
    o = cv2.resize(obj, (w, h), interpolation=cv2.INTER_AREA)
    x0, y0 = int(foot_x - w / 2), int(foot_y - h)
    x0, y0 = max(0, min(frame.shape[1] - w, x0)), max(0, min(frame.shape[0] - h, y0))
    mask = np.zeros((h, w), np.float32)
    m = max(1, int(min(w, h) * 0.04))                      # near-rectangular mask, ~4% soft edge: keeps the bottle crisp
    mask[m:h - m, m:w - m] = 1.0
    mask = cv2.GaussianBlur(mask, (0, 0), max(0.8, m / 1.5))[..., None]
    roi = frame[y0:y0 + h, x0:x0 + w].astype(np.float32)
    frame[y0:y0 + h, x0:x0 + w] = (mask * o + (1 - mask) * roi).astype(np.uint8)
    return (x0, y0, x0 + w, y0 + h)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--background", type=Path, default=ROOT / "datasets" / "one-by-one-person-detection.mp4")
    ap.add_argument("--object-clip", type=Path, default=ROOT / "datasets" / "bottle-detection.mp4")
    ap.add_argument("--out", type=Path, default=ROOT / "datasets" / "sim_bottle_drop.mp4")
    ap.add_argument("--object-height-frac", type=float, default=0.5, help="bottle height as a fraction of the person's height")
    args = ap.parse_args()

    det = YoloDetector(ROOT / "models" / "weights" / "yolov8n.pt", conf=0.25)
    bottle, bscore = best_bottle(det, args.object_clip)
    hist = person_track(det, args.background)
    idx = sorted(hist)
    drop = idx[int(len(idx) * 0.35)]                          # the "drop" happens 35% into the person's walk
    x1, y1, x2, y2 = hist[drop]
    obj_h = (y2 - y1) * args.object_height_frac
    foot_x, foot_y = (x1 + x2) / 2 + (x2 - x1) * 0.6, y2        # beside the person's feet
    start, end = max(0, idx[0] - 30), idx[-1] + 150            # lead-in and a long tail so the bottle is seen settled
    cap = cv2.VideoCapture(str(args.background))
    fps, W, H = cap.get(cv2.CAP_PROP_FPS), int(cap.get(3)), int(cap.get(4))
    cap.set(cv2.CAP_PROP_POS_FRAMES, start)
    w = cv2.VideoWriter(str(args.out), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    n = 0
    for i in range(start, end + 1):
        ok, im = cap.read()
        if not ok:
            break
        if i >= drop:
            paste(im, bottle, foot_x, foot_y, obj_h)
        w.write(im); n += 1
    w.release(); cap.release()
    info = {"out": str(args.out), "frames": n, "fps": fps, "size": [W, H], "drop_frame_in_clip": drop - start,
            "drop_time_s": round((drop - start) / fps, 1), "person_track_len": len(idx), "bottle_source_score": round(bscore, 3),
            "NOTE": "STAGED SIMULATION. Real background pixels + real bottle cut-out; the drop never happened."}
    args.out.with_suffix(".json").write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
