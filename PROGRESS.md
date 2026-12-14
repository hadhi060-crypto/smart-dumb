# SmartDump AI - Progress

Current: Phase 7 (corporation + public apps done; review buttons, live camera, monitoring still open).

| Phase | Name | Status | Steps done | Notes |
|---|---|---|---|---|
| 1 | Foundation and database | DONE | 1.1 1.2 1.3 | 32 tables on real PostgreSQL 18.1 + PostGIS 3.7; upgrade/downgrade/upgrade verified |
| 2 | Backend core | DONE | 2.1 2.2 2.3 | 42 pytest tests green on the real DB |
| 3 | AI pipeline core | DONE | 3.1 3.2 3.3 | GPU run measured: 647 frames, 20.7 FPS pipeline / 37 FPS inference (RTX 2050, YOLOv8n) |
| 4 | First vertical slice | DONE | 4.1 4.2 4.3 | `tests/end_to_end/run_vertical_slice.py`: 13/13 checks; portal 11 vitest tests |
| 5 | Event intelligence and evidence | DONE (with caveats) | 5.1 5.2 5.3 | see caveats in the session log; `tests/end_to_end/run_vertical_slice.py` 27/27 |
| 6 | Incidents and municipal workflow | DONE (API only; UI is Phase 7) | 6.1 6.2 6.3 | backend+ai-engine pytest 176 passed |
| 7 | Frontends, live camera, monitoring | NOT STARTED | - | |
| 8 | Hardening, demo and freeze | NOT STARTED | - | |

Statuses: NOT STARTED - IN PROGRESS - BLOCKED (reason) - DONE

## Real environment (differs from the spec - measured by `infrastructure/scripts/check_env.py`)
- Windows 11, no admin rights, no Docker. GPU is an **RTX 2050 (4 GB)**, not an RTX 5060 (8 GB). Python 3.11 (venv `.venv`), Node 22.16.
- Consequence: Phase 3+ uses YOLOv8n (nano). No performance claim made for 8 GB hardware.
- Database: portable PostgreSQL 18.1 + PostGIS 3.7.0 on port 5433 (see documentation/deployment/local-database.md). Docker Compose file exists but was never run here.
- Disk: C: is almost full (<1 GB). Large installs/caches go to D: (`D:\smartdump-tmp`).

## Decisions taken without asking (user said "don't ask me") - all [PROPOSED], confirm later
- Session lifetime 8 h; citizens report anonymously with tracking codes (accounts optional); event-type enums and payload as in CLAUDE.md section 7.
- Column design for all 32 tables is mine (Establishment 5 was not available): documentation/database/schema.md.
- No Git remote and no `git init` yet.
- `smartdump_ai` import shim so the folder layout of CLAUDE.md section 5 and `python -m smartdump_ai.run` both hold.

## Session log
### 2026-12-14 - Phases 1-2 complete
- Done: repo skeleton; env script + report; migration (32 tables, 4 GiST indexes, verifier<>submitter CHECK + composite FK);
  Flask app factory, health (200/503), auth (Argon2id, opaque sessions, CSRF, rate limit), RBAC decorator, audit service,
  admin user/role endpoints, create-admin CLI, OpenAPI at /api/v1/docs; contracts v1 (ai_event, evidence_metadata) with valid/invalid
  examples, contract tests, generated TS + Zod types in frontend/shared.
- Tests (real results): `pytest backend/tests` -> 42 passed (real PostGIS test DB, migrations run fresh each session).
- Left: nothing for phases 1-2 except items below.
- Open items: Docker Compose untested; ADR-192 still Proposed; Git remote unknown.

### 2026-12-14 - Phases 3-4 complete
- Phase 3: sources (file/simulation), YOLO wrapper, ByteTrack, zones, run metadata, CLI. `pytest ai-engine/tests` -> 17 passed incl. a REAL GPU run.
  Measured on RTX 2050 4 GB with YOLOv8n on the public sample clip (647 frames, 768x432): pipeline 20.7 FPS, inference 37.0 FPS,
  379 detections -> 10 tracks, 10 zone events. These numbers are for THIS laptop only.
- Phase 4: HMAC ingestion API, idempotency, contract validation, audit, SQLite outbox + retrying sender, review queue/detail API,
  AI Review Portal (React 19 / TS strict / Tailwind 4 / TanStack Query), `debug_test_event` rule (TEMPORARY, removed in Phase 5).
  Tests: backend 77 (incl. 9 outbox<->real backend integration), frontend 11, e2e script 13/13 checks.
- Incident found: Ultralytics AutoUpdate ran the *global* Python 3.10 `pip` and installed `lap` + `numpy` there. Both were uninstalled again
  (they had been created minutes earlier, nothing depended on them) and `YOLO_AUTOINSTALL=False` is now forced in `smartdump_ai/__init__.py`.
- Real-world caveat: the sample clip is public footage of people/cars, NOT a dumping site. COCO has no waste class.

### 2026-12-14 - Phase 5 complete (with caveats)
- Done: four event state machines + thresholds (per source/zone); evidence ring buffer + H.264 clip + snapshot + SHA-256 (bundled ffmpeg via imageio-ffmpeg);
  `GET /api/v1/evidence/{id}` (RBAC, hash check, audit, Range); `flask reconcile-evidence`; zone registration endpoint; evidence player in the review portal;
  debug rule deleted; per-group detector thresholds (waste 0.10); evaluation script + manifest.
- Tests (real results): `pytest` (backend + ai-engine) -> **149 passed**; portal vitest -> 14 passed; e2e `run_vertical_slice.py` -> 27/27.
  24 synthetic-track tests cover positives AND negatives, including "person walks past waste -> no event".
- Evaluation (`documentation/testing/event_evaluation.md`), RTX 2050 + YOLOv8n:
  * real/public footage: 3 clips, 3,230 frames -> 1 false positive (a conveyor-belt clip where a worker leaves a bottle: the rule did what it says, in the wrong context).
  * staged SIMULATION: 1 clip, 451 frames -> 1 true positive with complete evidence. This is NOT a real-world accuracy figure.
  * Real-clip labels are ASSUMED (no human review); thresholds were NOT tuned on these clips.
- CAVEATS (not met by the spec's wording): "real clips produce sensible candidates" is only shown on a staged clip; there are no labelled dumping-site clips and no
  waste-trained model (COCO proxy classes). Ground-truth footage from the real site is needed before any accuracy claim.
- Found/fixed along the way: Shapely-free location read-back (latent bug), test-module name clashes between backend and ai-engine, reconcile caught 2 orphan files from my own manual run.

### 2026-12-14 - Phase 6 complete (backend API; no UI yet)
- Done:
  * 6.1 `POST /api/v1/events/{id}/review` (accepted / rejected / needs_more_evidence, reason mandatory, audited in the same transaction); state-machine module
    `services/state_machines.py`; accepting creates or correlates an incident (same zone OR <=50 m, within 24 h of a live incident) + `incident_history`.
    AI event and incident remain separate rows. `GET /incidents`, `/incidents/{id}` (flags `has_test_data`, `source_types`), `POST /incidents/{id}/status`.
  * 6.2 cases / assignment / cleanup submission (multipart photos, magic-byte check, 10 MB cap, EXIF stripped by re-encode, random file names under the evidence dir) /
    independent verification. Verified -> case `verified` + incident `resolved`; rejected -> incident `reopened`, case `rejected_cleanup`, a supervisor reassigns.
    Migration `a1c4e2f9b7d3` adds DB triggers: an incident cannot be `resolved`, nor a case `verified`, without a verified verification record (INV-05).
    INV-15 enforced by the service (403 `self_verification`, audited) AND the DB CHECK (tested by bypassing the service).
  * 6.3 anonymous reports `POST /public/reports` (rate limited 10/h/IP), tracking codes (`SD-XXXXX-XXXXX-XXXXX-XXXXX`, ~99 bits), duplicate merge (30 m / 48 h) and
    link to nearby live incident, staff report handling (`/reports`), public projection (`/public/reports/{code}`, `/public/hotspots` on a ~550 m grid, `/public/stats`).
- Tests (real results): `pytest backend/tests ai-engine/tests` -> **176 passed** (66 new in this phase + earlier suites). Includes leak tests that scan every public payload
  for contacts, internal notes, officer/reviewer names, evidence/paths/hashes, source details and internal UUIDs, plus RBAC denials, CSRF, upload abuse, rate limits.
- Interpretation choices (all [PROPOSED], to confirm): "failed verification reopens and reassigns" = incident `reopened`, case `rejected_cleanup`, then a supervisor
  must assign again (no automatic re-assignment). Any officer may act as supervisor/verifier; the verifier just cannot be the submitter of the latest submission.
  Public API never shows source type (could disclose camera locations); it shows only `includes_test_data`.
- Not done / limits: no UI yet (Phase 7); report photos are stored but not shown publicly; `AssignInSchema` has no capacity/skills logic.

### 2026-12-15 - Phase 7 (part 1): Corporation Dashboard + Public PWA
- Done:
  * `frontend/corporation` (port 5174): login, overview (counts + Recharts bar chart), incident list with status filter + Leaflet map, incident detail
    (source-type/test-data badges, history, create case, close as invalid), cases list ("only mine"), case detail (assign, officer cleanup upload as multipart,
    verifier screen with approve/reject; submitter sees "another officer must verify"), citizen reports screen (link / open incident / reject).
    Role-based navigation is cosmetic; the API re-checks every call.
  * `frontend/public` (port 5175): report form (map pin, "use my location", description, <=3 photos, optional contact), tracking-code lookup, public hotspot
    map + list + progress counts. Installable PWA: manifest, icons, service worker (shell cached; /api never cached; reports are NOT queued offline).
  * `frontend/shared`: multipart support in the API client, form fields, shared LoginForm, Leaflet `MapView`.
- Tests (real results): Vitest corporation 18 passed, public 12 passed, ai-review 14 passed; `tsc` clean for all four workspaces; production builds succeed.
  Live smoke test through the Vite proxy against the running backend: hotspots GET, a multipart report with a PNG (201 + tracking code), tracking lookup (200).
  That smoke report ("SMOKE TEST from UI check - ignore", code SD-V2ER7-8M337-J7R6M-4AV73) now exists in the DEV database.
- NOT verified: no real browser run yet (Playwright is Phase 8), so map tile rendering, geolocation permission prompts, service-worker install and
  PWA "Add to home screen" are untested in a browser. Map tiles need internet (OpenStreetMap). The service worker is registered only in production builds.
- Still open in Phase 7: Accept/Reject buttons in the AI Review Portal, live RTSP source (untestable here), monitoring (heartbeats + health view).
- Dev setup: map centre defaults to a generic point; set VITE_MAP_LAT / VITE_MAP_LON / VITE_MAP_ZOOM in `frontend/<app>/.env` to change it.
