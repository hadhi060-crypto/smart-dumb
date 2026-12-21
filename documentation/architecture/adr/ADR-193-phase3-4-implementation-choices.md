# ADR-193: Phase 3-4 implementation choices (AI pipeline, ingestion, outbox)

- **ID:** ADR-193
- **Status:** Proposed
- **Date:** 2026-12-14
- **Owner:** Members 1 and 3
- **Depends on:** ADR-192

## Context
Phases 3-4 needed concrete choices that CLAUDE.md leaves open or marks [PROPOSED]. They were made without Establishment 1-11 texts and without user input (user instruction: "don't ask me").

## Decision
1. **HMAC format:** `HMAC-SHA256(secret, METHOD "\n" PATH "\n" TIMESTAMP "\n" BODY)`, hex; headers `X-Client-Id`, `X-Timestamp` (unix seconds), `X-Signature`; +/-300 s window. Implemented independently in `backend/security/hmac_auth.py` and `ai-engine/integrations/backend_client.py`; a test asserts they agree.
2. **Single AI client identity** from `.env` (`AI_CLIENT_ID/SECRET`). It is not a login user; it can reach only `/api/v1/ai/*` (INV-07).
3. **Outbox:** SQLite, FIFO with head-of-line blocking (a run must exist before its events). Retry with exponential backoff (cap 60 s) on network errors, 5xx, 408/429, 401/403 and on 422 codes `unknown_source|unknown_model|unknown_run` (prerequisite not registered yet). Other 4xx are dead-lettered and do not block later messages.
4. **Idempotency:** unique `ai_events.idempotency_key`; a replay returns HTTP 200 with the original id (first call is 201).
5. **Sources are registered by an administrator**, not by the AI engine; the AI uses a deterministic source id (uuid5 of the file path) so the admin can register it ahead of time.
6. **Model choice:** YOLOv8n (COCO) baseline. The target machine has an RTX 2050 with 4 GB VRAM (spec assumed RTX 5060 8 GB). COCO has no waste class: `configuration/classes_coco_baseline.json` maps a *proxy* list of loose-object classes to the `waste` group purely to exercise the pipeline. Real waste weights are a Phase 5 task.
7. **ByteTrack** via Ultralytics' `BYTETracker`, wrapped so downstream code sees only our `Detection` and `Track` types (INV-01).
8. **Import shim** `smartdump_ai/__init__.py` extends the package path to `ai-engine/` so the stage folders keep the CLAUDE.md layout and `python -m smartdump_ai.run` works.
9. **Temporary `debug_test_event` rule** (`event_intelligence/debug_rule.py`): fires on person zone-entry, every event says DEBUG in `reasoning`. **Deleted in Phase 5** (replaced by the four state machines in `event_intelligence/`).

## Alternatives
Per-source HMAC keys; AI-side source registration; parallel outbox delivery; BoT-SORT.

## Consequences
Single shared secret is adequate for one AI process on one host, not for multiple sites. Head-of-line blocking trades throughput for ordering simplicity.
