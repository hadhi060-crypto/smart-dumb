# Event intelligence rules (M4) - Phase 5

Code: `ai-engine/event_intelligence/` (`zone_state.py`, `machines.py`, `engine.py`, `thresholds.py`).
Tracks in -> `EventCandidate` out. A track is never an event by itself (INV-02); every event lists its reasoning steps.
All thresholds are **starting values, not tuned** (`ai-engine/configuration/thresholds.json`, overridable per source and zone).
Pixel thresholds depend on camera resolution and placement and must be calibrated per camera.

| Event | Fires when | Does NOT fire when |
|---|---|---|
| suspected_dumping | waste first detected *inside* the zone (not at run start, not carried in), an actor (person/vehicle) was within `proximity_px` when it appeared, it stays put `persist_s`, and the actor then leaves / moves > 1.5x`proximity_px` away | a person merely walks past or stands next to waste; waste was already there; waste moves with a person; nobody near when it appeared; actor stays beside it for `actor_leave_within_s` |
| unattended_waste | settled waste in the zone for `unattended_after_s` with no actor within `proximity_px` for `no_actor_within_s` | an actor keeps coming near it; not settled |
| accumulation | >= `accumulation_min_items` separate settled items together for `accumulation_hold_s`; re-arms after the zone clears | fewer items; items still moving. Counts items only: image-space area is NOT physical volume |
| removal_observed | a waste item settled >= `removal_min_persist_s` disappears while an actor is adjacent and is not re-detected within `removal_confirm_s` | it vanishes with nobody near (detector loss); it re-appears under a new track id in the same place |

Each machine emits at most once per object/episode. `score` is a heuristic rule score in [0,1] (INV-06), listed with its rule in `reasoning`.
Track-id switches (a lost waste track replaced by a new one at the same place within `reid_gap_s`) are merged so they cannot look like a new dumping.

## Known limits (honest)
- Waste detection is a COCO *proxy* (bottle, backpack, handbag, suitcase, cup, bowl). A real waste model is still needed (not available here).
- Rules were checked on synthetic tracks (24 unit tests) and on a small clip set: see `documentation/testing/event_evaluation.md`.
- Only static cameras are supported; a moving/shaking camera will break the "stationary" test.
