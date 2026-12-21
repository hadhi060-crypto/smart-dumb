# Authentication, sessions, RBAC (Phase 2) - [PROPOSED] matrix, see ADR-192

- Passwords: Argon2id (argon2-cffi). Unknown e-mail and wrong password return the identical 401 and take similar time.
- Sessions: opaque random token in an HttpOnly, SameSite=Strict cookie (`Secure` when `SESSION_COOKIE_SECURE=1`, i.e. behind HTTPS).
  Only the token's SHA-256 is stored in `identity.user_sessions`. Default lifetime 480 minutes (`SESSION_LIFETIME_MINUTES`).
- CSRF: every non-GET request authenticated by cookie must send `X-CSRF-Token` equal to the session's token (returned by login / `GET /auth/me`).
- Login rate limit: `LOGIN_RATE_LIMIT` (default 10/minute per IP, in-memory store; fine for a single-host deployment).
- All checks run server-side (INV-09). `@require_permission("code")` returns 401 (no/invalid session), 403 (missing permission or CSRF).
- Audit (INV-14): `audit.record()` writes inside the caller's transaction. Phase 2 audits: login, failed login, logout, user created, roles changed, user (de)activated.

| Role | Permissions |
|---|---|
| administrator | users.manage, audit.view, monitoring.manage, health.view |
| ai_reviewer | events.view, events.review, evidence.view, health.view |
| municipal_officer | incidents.view, incidents.manage, cases.manage, cases.assign, cases.submit_cleanup, cases.verify, evidence.view, reports.manage, health.view |
| citizen | reports.submit (anonymous reporting with tracking codes is the default) |
| ai_system_client | ai.ingest, ai.health only (INV-07) |

Safeguards: the last active administrator cannot be demoted or deactivated. Deactivating a user revokes their sessions.
The "Supervisor/Verifier" split is NOT implemented yet; independence is enforced by `verified_by <> submitted_by` (INV-15) instead.
