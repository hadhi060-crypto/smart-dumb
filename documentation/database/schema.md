# Database schema (32 tables, 6 schemas) - column design is [PROPOSED], see ADR-192

Source of truth: `backend/models/*.py`; migration `backend/migrations/versions/637f09aff53e_initial_schema.py`.
Conventions: UUID PKs (`gen_random_uuid()`), `timestamptz` UTC, status columns are TEXT + CHECK (lists in `models/enums.py`),
geometry in SRID 4326 with GiST indexes, supplementary metadata only in JSONB.

| Schema | Owner | Tables |
|---|---|---|
| identity | Member 3 | users, roles, permissions, user_roles, role_permissions, user_sessions |
| monitoring | Member 3 | locations, cameras, video_sources, monitoring_zones |
| intelligence | Members 1+3 | models, processing_runs, object_tracks, ai_observations, ai_events, evidence_assets, event_evidence, event_reviews |
| incidents | Member 3 | incidents, incident_events, citizen_reports, incident_reports, report_evidence, incident_history |
| operations | Member 3 | municipal_cases, assignments, cleanup_submissions, verification_records, cleanup_evidence |
| governance | Shared | audit_logs, notifications, system_health |

Key design choices
- `ai_events.idempotency_key` UNIQUE: replays are deduped (backend returns the original result).
- `ai_events.score` is CHECKed to 0..1 and named `score`, never `probability` (INV-06). `source_type` is on runs and events (INV-12). `is_manual` marks hand-inserted records.
- `verification_records` carries `submitted_by` with a composite FK to `cleanup_submissions(id, submitted_by)` and `CHECK (verified_by <> submitted_by)` (INV-15).
- `evidence_assets.sha256` + `size_bytes` support reconciliation (INV-13). `relative_path` is unique.
- `citizen_reports.reporter_contact` is restricted and must never appear in a public projection (INV-10).
- `system_health.status='gap'` with `period_start/end` records outages explicitly (INV-11).
- `session` tokens are stored only as SHA-256 hashes.
- Audit/evidence-linked rows have no cascading deletes.
