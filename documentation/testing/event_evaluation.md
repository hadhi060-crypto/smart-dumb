# Event evaluation (generated)

Generated 2026-12-14 23:03 by `infrastructure/scripts/evaluate_events.py`.

## Setup (read before quoting any number)
- Hardware: NVIDIA GeForce RTX 2050 (4 GB), Windows-10-10.0.26200-SP0; model YOLOv8n COCO baseline (weights sha256 `f59b3d833e2ff32e...`).
- Detector score thresholds: person/vehicle >= 0.25, waste >= 0.1 (waste = COCO PROXY classes, no real waste model yet).
- Event thresholds: `thresholds.json` sha256 `e07ec03a7a16` (starting values, NOT tuned on these clips).
- Real-clip labels are ASSUMED (`expected: []`), not human-reviewed frame by frame. The simulation clip is STAGED.
- Tiny dataset. These are smoke-test figures, not an accuracy claim.

## Summary by source type (never mixed)

| source_type | clips | frames | TP | FP | FN |
|---|---|---|---|---|---|
| recorded_video | 3 | 3230 | 0 | 1 | 0 |
| simulation | 1 | 451 | 1 | 0 | 0 |

## Per clip

| clip | source_type | frames | conditions | label review | events emitted | TP | FP | FN |
|---|---|---|---|---|---|---|---|---|
| `datasets/sample_person_bicycle_car.mp4` | recorded_video | 647 | public street footage, daylight, people/bicycles/cars passing, 768x432 | assumed, unreviewed | none | 0 | 0 | 0 |
| `datasets/one-by-one-person-detection.mp4` | recorded_video | 1394 | public indoor/corridor footage, people walking one by one, 768x432, 10 fps | assumed, unreviewed | none | 0 | 0 | 0 |
| `datasets/bottle-detection.mp4` | recorded_video | 1189 | public footage of bottles moving on a conveyor, 640x360 (a moving belt is NOT dumping) | assumed, unreviewed | suspected_dumping (score 0.8) | 0 | 1 | 0 |
| `datasets/sim_bottle_drop.mp4` | simulation | 451 | STAGED: real person pixels + a real bottle cut-out pasted at their feet at t=12.5s (datasets/sim_bottle_drop.json). Simulation only. | constructed, exact | suspected_dumping (score 0.8) | 1 | 0 | 0 |
