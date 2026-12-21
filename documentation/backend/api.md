# Backend API (Phase 2)

Run (from `backend/`): `flask --app app run --debug`. OpenAPI UI: `/api/v1/docs`, spec: `/api/v1/openapi.json`.
All errors: `{"error": {"code", "message", "details"}}`. Every response carries `X-Request-ID`.

| Method | Path | Permission |
|---|---|---|
| GET | /api/v1/health | none (200, or 503 when DB is down) |
| POST | /api/v1/auth/login | none (rate limited) |
| POST | /api/v1/auth/logout | any logged-in user |
| GET | /api/v1/auth/me | any logged-in user |
| GET/POST | /api/v1/users | users.manage |
| PUT | /api/v1/users/{id}/roles | users.manage (audited) |
| PUT | /api/v1/users/{id}/active | users.manage (audited) |
| GET | /api/v1/roles | users.manage |

First admin: `flask --app app create-admin --email you@example.org` (prompts for the password; also seeds roles/permissions).
`flask --app app seed-rbac` is idempotent.

Layering: `api` (thin blueprints) -> `services` (rules, transactions, audit) -> `repositories` (queries) -> `models`.


## Phase 6 additions (incidents, cases, reports, public)
| Method | Path | Permission |
|---|---|---|
| POST | /api/v1/events/{id}/review | events.review (decision + mandatory reason; accepted creates/correlates an incident) |
| GET | /api/v1/incidents, /incidents/{id} | incidents.view |
| POST | /api/v1/incidents/{id}/status | incidents.manage (`resolved` refused: only via verification) |
| POST | /api/v1/incidents/{id}/cases | cases.manage |
| GET | /api/v1/cases, /cases/{id}, /cases/assignees | incidents.view / cases.assign |
| POST | /api/v1/cases/{id}/assign | cases.assign |
| POST | /api/v1/cases/{id}/cleanup | cases.submit_cleanup (multipart `photos`, `notes`; assignee only) |
| POST | /api/v1/cases/{id}/verify | cases.verify (outcome verified/rejected; never the submitter) |
| GET/POST | /api/v1/reports ... | reports.manage (link, reject) / incidents.manage (create-incident) |
| POST | /api/v1/public/reports | none; rate limited; multipart lat, lon, description, contact, photos |
| GET | /api/v1/public/reports/{code}, /public/hotspots, /public/stats | none; whitelisted projection only |
