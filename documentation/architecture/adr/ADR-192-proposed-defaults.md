# ADR-192: Proposed implementation defaults (CLAUDE.md sections 6-8)
- ID: ADR-192
- Status: Proposed
- Date: 2026-12-14
- Owner: Members 1 and 3

## Context
Establishments 1-11 were unavailable when CLAUDE.md was written. These are defaults, not decisions.

## Decision (all PROPOSED)
1. State machines for ai_events, incidents, municipal_cases (CLAUDE.md section 6).
2. AI event payload v1 skeleton (section 7).
3. HMAC timestamp window of 5 minutes.
4. AI-side SQLite outbox with retry and backoff.
5. Supervisor/Verifier permission set inside Municipal Officer.
6. Incident correlation by location, zone and time window.
7. Citizen report duplicate merge by distance and time (30 m / 48 h; a report within 30 m of a live incident is linked to it).
8. Incident correlation radius 50 m, window 24 h. Public hotspots aggregated to a 0.005 degree (~550 m) grid.
9. Uploads: JPEG/PNG only, 10 MB per image, re-encoded (EXIF dropped), random names; 5 photos per cleanup, 3 per report; 60 MB request cap.
10. Rate limits: reports 10/hour/IP, tracking lookup 30/minute/IP (login 10/minute).
11. Failed verification: incident `reopened`, case `rejected_cleanup`; a supervisor must reassign (no automatic reassignment).
12. DB triggers forbid `resolved` / `verified` without a verified verification record (migration a1c4e2f9b7d3).
13. Public API shows `includes_test_data` but never source type or source identity.

## Alternatives
To be evaluated against Establishments 5 and 7.

## Consequences
Code built on these may need rework until each is accepted or superseded.

## Dependencies
Establishments 5 and 7 (not available).
