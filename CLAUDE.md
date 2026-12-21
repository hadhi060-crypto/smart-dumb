# CLAUDE.md — SmartDump AI (Full-Stack Scope, one-run build)

This file guides Claude Code when it builds the **full-stack part** of SmartDump AI:
- the Flask backend;
- the PostgreSQL + PostGIS database;
- the three React frontends.

Read this whole file before writing any code. **§0 tells you how to build everything in one continuous run.**

**Source of truth:** *SmartDump AI System Architecture Specification* (Establishments 1–12, baseline v1.2, ADR-001 … ADR-191).

> **Out of scope for this repo/session set:**
> - the AI processing engine (video, YOLO, tracking, event intelligence, evidence extraction);
> - camera hardware.
>
> These are built separately (Members 1 and 2) and connect to this system **only through the versioned AI-event contract and ingestion API** (§7).
> Until the real AI engine exists, a **mock AI client** (§9) sends contract-valid test events. Every mock event is labelled as test data and is **never presented as AI-generated**.

> **Gap notice.** Full texts of Establishments 1–11 (exact columns, endpoints, payload fields) were not available.
> Items marked **[PROPOSED]** are implementation defaults, not accepted decisions. In run mode, use them and the §0.3 defaults without asking. Record them all in ADR-192 (status `Proposed`) so the team can approve or change them after the build.

---

## 0. Run mode: build the WHOLE full-stack project in one continuous run

When the user says **"build it"** (or similar), build **all 6 phases in §11, in order, without stopping for approval**. Don't ask questions mid-run. Decide using the defaults in §0.3, log every assumption, and keep going.

### 0.1 Before writing code (once)
1. Read this whole file.
2. If `PROGRESS.md` exists, **resume** from the first step not marked `DONE`. Never redo finished steps.
3. Check the environment yourself: run `uname -a` or `ver`, `python --version`, `node --version`, `docker --version` and `docker compose version`. Record the results in `documentation/deployment/environment.md`. Adapt scripts to the detected OS.
4. Create `PROGRESS.md` (§11.3) and `ASSUMPTIONS.md`.
5. Write a one-screen build plan to `PROGRESS.md`, then **start immediately**.

### 0.2 The build loop (repeat for every step 1.1 → 6.3)
1. **Build** the step: code, migrations, schemas and UI.
2. **Run** it for real: start the server, apply migrations, build the frontend.
3. **Test** it: write the step's tests and run them. Fix failures and re-run, **up to 3 fix attempts per failure**.
4. **Gate:** all of the step's "Done when" checks pass → mark the step `DONE` in `PROGRESS.md` and `git commit -m "phase-N.x: <summary>"`.
5. **If a check still fails after 3 attempts**, mark it `BLOCKED (reason)` in `PROGRESS.md`. Add a `TODO(blocked)` in the code. Continue to the next step that doesn't depend on it. Never fake a pass, skip a test silently, or weaken a test to make it green.
6. **Update `PROGRESS.md` after every step.** It's your memory if the session runs out of context. A fresh session must be able to read it and carry on.

### 0.3 Defaults (use these instead of asking; log each one in `ASSUMPTIONS.md`)

| Open question | Default |
|---|---|
| OS | Detect it with commands (§0.1); don't ask |
| Git remote | Local repo only; no push |
| Exact columns | Design them from §6 and the §11 workflows; document in `documentation/database/schema.md` |
| Session lifetime | 8 hours, idle timeout 1 hour |
| Citizen accounts | None. Anonymous reports with a tracking code |
| Event enums | As in the §7 skeleton |
| HMAC window | ±5 minutes |
| Incident correlation | Same zone **or** within 50 m, and within 24 h, of an open incident |
| Citizen duplicate merge | Within 30 m and 48 h of an existing report or incident |
| Upload limits | JPEG, PNG or MP4; 10 MB for images, 50 MB for clips |
| Rate limits | Login 5/min/IP · reports 10/hour/IP · tracking lookup 30/min/IP |
| Seed users | One per role with documented demo passwords, **only via the seed script and only in dev** |
| Map default | Generic centre/zoom in `.env`; no real addresses hard-coded |
| Anything else unspecified | The simplest option consistent with §2 invariants; log it |

**Every default is [PROPOSED].** Summarise all of them in `ADR-192`, so the team can review them afterwards.

### 0.4 The only reasons to stop and ask

- A required tool is missing and can't be installed (e.g. Docker isn't installed or not running).
- An action would delete or overwrite files that Claude didn't create.
- A choice would break a §2 invariant.

In those cases, write the problem in `PROGRESS.md`, tell the user exactly what's needed, and stop.

### 0.5 Final report (end of the run)

Run the full test suite one last time, then report:
- each phase's status;
- real test counts (passed, failed, skipped);
- anything `BLOCKED` and why;
- the assumptions the team must review (from `ASSUMPTIONS.md`);
- the exact commands to start everything and open each app.

Never claim something works if it wasn't run.

### 0.6 Context management for a long run

- Keep the conversation lean. Don't paste whole files or long logs back into chat; summarise them.
- If the context is getting full, make sure `PROGRESS.md` is current, commit, and continue. A resumed session restarts from `PROGRESS.md`.
- If subagents are available, you may use them for self-contained pieces (e.g. one frontend app). The main session still owns `PROGRESS.md`, integration and the final test run.

---

## 1. What we are building

SmartDump AI is an AI-assisted waste-monitoring and municipal incident-management platform.

**Lifecycle:** `MONITOR → DETECT → ANALYSE → VALIDATE → PRESERVE EVIDENCE → PRIORITISE → ASSIGN → RESOLVE → VERIFY → INFORM`

The full-stack system owns the stages from **VALIDATE onward**:
- receiving AI event candidates;
- human review;
- incidents;
- municipal cases;
- cleanup and independent verification;
- citizen reports;
- public transparency;
- audit and health views.

---

## 2. Non-negotiable invariants

| ID | Invariant | Enforcement |
|---|---|---|
| INV-02/03 | An AI event is a candidate, not an incident | Incidents are created only by the backend after a review acceptance |
| INV-04 | An incident is not a municipal case | Separate tables; case creation is an explicit action |
| INV-05 | A cleanup submission is not a verified resolution | `resolved` status only through a verification record |
| INV-06 | AI scores are not probabilities | Field named `score`; the UI says "model score" |
| INV-07 | The AI service cannot create municipal outcomes | The AI-client role can only call ingestion and health endpoints |
| INV-08 | The backend is authoritative for state transitions | One state-machine service per entity |
| INV-09 | The frontend can't bypass permissions | Server-side RBAC on every endpoint |
| INV-10 | Public responses exclude restricted info | Dedicated public serializers plus leak tests |
| INV-11 | Outages ≠ no dumping | Health gaps are shown as gaps |
| INV-12 | live / recorded / simulated sources stay distinguishable | `source_type` is shown everywhere an event or incident appears |
| INV-13 | Evidence files and metadata reconcile | SHA-256 check on retrieval; reconciliation command |
| INV-14 | Critical human decisions are auditable | Audit row written in the same transaction |
| INV-15 | The verifier is not the cleanup submitter | Service check **and** DB CHECK constraint |

**Privacy:**
- No facial recognition.
- Never expose raw CCTV, identifiable people, plates, reporter contacts or internal notes publicly.
- Public hotspots are aggregated.
- Evidence access is authorised and audited.

**Honesty:**
- Mock or seeded data is always flagged as test data.
- A manually inserted record is never shown as AI-generated.

---

## 3. Architecture

```
[AI engine — external, later]  or  [Mock AI client — tools/]
        │  HMAC-signed, versioned REST (contract v1)
FLASK BACKEND (modular monolith, AUTHORITATIVE)
  ingestion → review → incidents → municipal ops → public projection
  auth/RBAC · audit · evidence access · health
        │
PostgreSQL 18 + PostGIS 3.7      Restricted evidence folder (local filesystem)
        │  REST only — frontends never touch the DB
Corporation Dashboard | AI Review Portal | Public Website (PWA)
```

**Do not introduce** Kafka, Kubernetes, Redis Streams, MQTT or microservices.

---

## 4. Tech stack

| Layer | Stack |
|---|---|
| Backend | Python 3.11, Flask, SQLAlchemy 2.0, Alembic, Marshmallow + Flask-Smorest (OpenAPI), pytest |
| Database | PostgreSQL 18 + PostGIS 3.7 in Docker Compose, UUID PKs, JSONB only for extra metadata |
| Security | Opaque server-side sessions, Argon2id, CSRF, HMAC-signed AI requests, SHA-256 evidence hashes, rate limiting |
| Frontend | React 19, TypeScript (strict), Vite 8, Node 26 LTS, Tailwind CSS 4, shadcn/ui, React Router, TanStack Query 5, React Hook Form, Zod, Leaflet, Recharts |
| Testing | pytest, Vitest + Testing Library, Playwright, MSW for frontend mocks |

- The OS is not confirmed. Check it before writing OS-specific scripts.
- Pin exact versions once they are verified.
- No major-version upgrades without an ADR.

---

## 5. Repository layout

```
SMARTDUMP-AI/
  backend/         api/ schemas/ services/ repositories/ models/ database/ security/
                   integrations/ background/ middleware/ migrations/ tests/
  frontend/        shared/ corporation/ ai-review/ public/
  contracts/       ai-events/ evidence/ api/ examples/
  tools/           mock_ai_client/  seed/
  infrastructure/  compose/ configuration/ scripts/
  tests/           e2e/ security/ acceptance/
  documentation/   architecture/adr/ database/ backend/ frontend/ security/ deployment/ demonstration/
  ai-engine/       (placeholder only — built by Member 1; do not implement here)
  .gitignore  .env.example  README.md  CLAUDE.md  PROGRESS.md
```

**Layering rules:**
- **Backend:** `api` (thin blueprints) → `services` (logic, transitions, transactions) → `repositories` → `models`. Blueprints never query the DB directly.
- **Frontend:** the three apps import only from `frontend/shared` (design system, API client, generated types, auth), never from each other.
- **Contracts:** JSON Schemas in `contracts/` are the single source. Backend schemas and frontend Zod/TS types must match them, and contract tests prove it.

---

## 6. Data model

There are 6 schemas and 32 tables:

| Schema | Tables |
|---|---|
| `identity` | users, roles, permissions, user_roles, role_permissions, user_sessions |
| `monitoring` | locations, cameras, video_sources, monitoring_zones |
| `intelligence` | models, processing_runs, object_tracks, ai_observations, ai_events, evidence_assets, event_evidence, event_reviews |
| `incidents` | incidents, incident_events, citizen_reports, incident_reports, report_evidence, incident_history |
| `operations` | municipal_cases, assignments, cleanup_submissions, verification_records, cleanup_evidence |
| `governance` | audit_logs, notifications, system_health |

- `object_tracks` and `ai_observations` exist for later AI integration. Create them, but don't build features on them.
- `security_events` is deferred. Use classified `audit_logs` rows instead.

**Conventions:**
- UUID v4 PKs.
- `timestamptz` in UTC.
- Geometry as `geometry(Point|Polygon,4326)` with GiST indexes.
- Status columns use CHECK constraints or enums.
- No cascading hard deletes across evidence or audit.
- Alembic only; never edit an applied migration.

**[PROPOSED] state machines:**
- `ai_events`: `pending_review → accepted | rejected | needs_more_evidence`
- `incidents`: `open → in_progress → cleanup_submitted → resolved | reopened`, plus `closed_invalid`
- `municipal_cases`: `created → assigned → cleanup_submitted → verified | rejected_cleanup → reassigned`

---

## 7. AI-event contract (the boundary with the AI team)

This is owned by Member 1 and approved by Members 1 + 3. The full-stack side implements the **receiver**.

**[PROPOSED] `contracts/ai-events/ai_event.v1.schema.json`:**
```json
{
  "schema_version": "1.0",
  "idempotency_key": "uuid",
  "source_id": "uuid", "source_type": "live_camera|recorded_video|simulation",
  "processing_run_id": "uuid", "model_id": "uuid",
  "event_type": "suspected_dumping|unattended_waste|accumulation|removal_observed",
  "started_at": "ts", "ended_at": "ts", "zone_id": "uuid|null",
  "score": 0.0, "reasoning": [{"rule": "string", "detail": "string"}],
  "track_refs": ["uuid"],
  "evidence": [{"kind": "snapshot|clip", "path": "relative", "sha256": "hex", "bytes": 0, "captured_at": "ts"}],
  "evidence_complete": true
}
```

**Transport:**
- `POST /api/v1/ai/events` with headers `X-Client-Id`, `X-Timestamp` and `X-Signature` (HMAC-SHA256 of method + path + timestamp + body).
- Reject requests outside a ±5-minute window [PROPOSED].
- Idempotent on `idempotency_key`: a replay returns the original result.

**Rules:**
- Every payload carries `schema_version`.
- Breaking changes need a version bump, a migration plan and updated tests.
- Contract changes need approval from Members 1 + 3 (AI side) or Members 3 + 4 (frontend API).

---

## 8. Roles and security

**Roles:** Administrator, AI Reviewer, Municipal Officer (with supervisor and verifier permissions [PROPOSED]), Citizen, AI System Client.

**Sessions:** server-side `user_sessions`, cookies set HttpOnly, Secure and SameSite, CSRF protection on state changes.

**Rate limits:** login, citizen reports and tracking-code lookups.

**Tracking codes:** high-entropy and non-sequential; they reveal only the public projection.

**Uploads:**
- Check the type by magic bytes and enforce a size cap.
- Strip EXIF where it isn't needed.
- Store outside the web root, with random file names.

**Evidence:** served only through an authorised, audited endpoint. Never as static files.

**Secrets:** only in `.env` (git-ignored). Keep `.env.example` up to date.

---

## 9. Mock AI client (stand-in for the real AI engine)

`tools/mock_ai_client/` is a small Python CLI that:
1. registers a model named `MOCK-CLIENT` and a processing run;
2. builds contract-valid events from templates in `contracts/examples/`;
3. copies sample images or clips into the evidence folder and computes their SHA-256 hashes;
4. signs each request with HMAC and posts it;
5. can replay a request (to test idempotency) and send invalid payloads (to test rejection).

**Rules:**
- The backend marks events from `MOCK-CLIENT` with `is_test_data=true`.
- Every UI shows a visible **"Test data"** badge on these events.
- The mock client must never write to the DB directly. It goes through the API, like the real engine will.
- When the real AI engine arrives, it replaces the mock with **no backend changes**. That's the point of the contract.

---

## 10. Frontend rules

- There are 3 apps: `corporation`, `ai-review` and `public` (PWA). Shared code lives in `frontend/shared`.
- All state comes from the backend through TanStack Query. The UI never decides approval, acceptance or verification.
- Every view has loading, empty and error states. Every page is responsive, with basic accessibility (labels, focus, contrast).
- Before an endpoint exists, use MSW mocks built from `contracts/examples/`.
- Show `source_type` and the test-data badges wherever events or incidents appear.

---

## 11. Step-by-step build plan (6 phases)

### 11.1 Phase map

| Phase | Name | Ends with |
|---|---|---|
| 1 | Foundation and database | Repo, environment check, all 32 tables migrated |
| 2 | Backend core | Flask API with auth, RBAC, audit, contracts |
| 3 | **Review slice** | Mock AI → ingestion → DB → AI Review Portal with evidence |
| 4 | Incidents and municipal workflow | Review → incident → case → cleanup → verify; citizen and public APIs |
| 5 | Corporation Dashboard and Public PWA | Every workflow usable in the UI |
| 6 | Monitoring, hardening, demo | Health view, security tests, backup, E2E, demo script |

Each phase has numbered steps (2.1, 2.2, …). In run mode (§0), all 18 steps are built in order in one continuous run.

### 11.2 Phase details

#### Phase 1 — Foundation and database

**Steps:**
1. **Repository.**
   - Create the §5 tree, README skeleton, `.gitignore` and `.env.example`.
   - Create `PROGRESS.md` and an ADR template.
   - Add `ADR-192`, recording the [PROPOSED] items as `Proposed`.
2. **Environment check.**
   - Write `infrastructure/scripts/check_env.py`. It reports the OS, Python, Node, npm, Docker and free disk space.
   - Run it yourself; it writes the results to `documentation/deployment/environment.md`.
3. **Database.**
   - Docker Compose for PostGIS, with a volume and a healthcheck.
   - Alembic migrations create the 6 schemas, the `postgis` and `pgcrypto` extensions, and all 32 tables.
   - Include FKs, CHECKs, GiST indexes and `verified_by <> submitted_by`.
   - Document columns in `documentation/database/schema.md`.

**Done when:**
- There are no secrets in git.
- The env script runs and its output is recorded.
- `alembic upgrade head` and `downgrade base` both work.
- All 32 tables and their key constraints exist.

**Defaults:** local Git only; the env script runs itself (detect the OS); design the columns yourself and document them (§0.3).

#### Phase 2 — Backend core

**Steps:**
1. **Flask skeleton.**
   - App factory with `.env` config.
   - SQLAlchemy sessions.
   - `/api/v1` blueprints.
   - OpenAPI at `/api/v1/docs`.
   - Error shape `{error:{code,message,details}}`.
   - Request-ID logging.
   - `GET /api/v1/health`, which checks the DB.
   - pytest with a test DB.
2. **Auth, RBAC and audit.**
   - Argon2id password hashing.
   - Sessions and CSRF protection.
   - Seeded roles and permissions.
   - A `@require_permission` decorator.
   - An `audit.record()` service that writes in the caller's transaction.
   - Admin user endpoints.
   - A CLI command that creates the first admin.
   - Login rate limit.
3. **Contracts.**
   - AI-event and evidence-metadata JSON Schemas, with valid and invalid examples.
   - Contract tests.
   - A script that generates TS and Zod types into `frontend/shared`.

**Done when:**
- `/health` returns 200 with the DB up and 503 with it down.
- The OpenAPI page loads.
- The RBAC test matrix passes, with a denial case for every role.
- Logins and role changes are audited.
- Contract tests pass.

**Defaults:** 8-hour sessions; no citizen accounts; enums as in §7 (§0.3).

#### Phase 3 — Review slice ⭐

**Steps:**
1. **Ingestion API.**
   - Model and processing-run registration.
   - `POST /api/v1/ai/events`: HMAC check, timestamp window, idempotency and contract validation.
   - Save the event as `pending_review`.
   - An audit row.
   - The AI-client role is limited to ingestion and health endpoints.
2. **Mock AI client and evidence.**
   - Build `tools/mock_ai_client` (§9).
   - Persist evidence metadata.
   - `GET /api/v1/evidence/{id}`: authorised roles only, audited, with a hash check.
   - A reconciliation command.
3. **AI Review Portal v1.**
   - `frontend/shared`: Vite, React 19, TS strict, Tailwind 4, shadcn/ui, a TanStack Query API client, and auth context.
   - `frontend/ai-review`:
     - login;
     - review queue with filters;
     - detail page with provenance, source-type and test-data badges, reasoning, snapshots and a clip player.

**Done when:**
- A mock event appears in the portal with playable evidence.
- A replay doesn't create a duplicate.
- A bad signature gets 401.
- An invalid payload gets 400 with a clear error.
- A non-reviewer is denied.
- A tampered evidence file is detected.
- Evidence is not reachable as a static URL.

#### Phase 4 — Incidents and municipal workflow

**Steps:**
1. **Review → incident.**
   - Accept, reject and needs-more-evidence decisions, each with a reason and audited.
   - A state-machine service that blocks invalid transitions.
   - Accepting creates or correlates an incident (location, zone and time window [PROPOSED]).
   - `incident_history`.
   - The AI event and incident stay separate records.
2. **Municipal operations.**
   - Cases and assignments.
   - Cleanup submission with secure upload.
   - Verification by a **different** user (service check plus DB constraint).
   - A failed verification reopens and reassigns.
   - An incident reaches `resolved` only through a verification record.
3. **Citizens and the public.**
   - Rate-limited report submission (photo, location, description).
   - Tracking codes.
   - Duplicate merge by distance and time [PROPOSED].
   - Report-to-incident links.
   - Public serializers.
   - Aggregated hotspot endpoint.

**Done when:**
- The full API loop works: review → incident → case → cleanup → verify → resolved.
- Self-verification is rejected.
- Every step is audited.
- **Leak tests prove** that public responses never include reporter contacts, notes, raw evidence, officer details or plates.

#### Phase 5 — Corporation Dashboard and Public PWA

**Steps:**
1. **Corporation Dashboard** (`frontend/corporation`).
   - Incident list, filters and detail.
   - Leaflet map.
   - Case creation and assignment.
   - Officer cleanup submission.
   - Verifier screen.
   - Recharts summary cards.
2. **Public PWA** (`frontend/public`).
   - Report form with map pin and photo.
   - Tracking-code lookup.
   - Public map of aggregated hotspots and statuses.
   - Installable PWA with a manifest and service worker.
3. **AI Review Portal completion.**
   - Decision actions wired to the Phase 4 APIs.
   - Linked-incident view.

**Done when:**
- Every Phase 4 workflow works through the UI.
- Pages are responsive and pass basic accessibility checks.
- Role-based navigation works, with the server still enforcing permissions.
- Vitest suites pass.

#### Phase 6 — Monitoring, hardening, demo

**Steps:**
1. **Monitoring.**
   - `system_health` ingestion endpoint (used by the AI engine and camera later).
   - A health and errors view.
   - Coverage gaps shown as gaps.
   - P1: hotspot analytics and advanced filters, only if everything else is stable.
2. **Hardening.**
   - Security suites: RBAC matrix, CSRF, upload abuse, rate limits, evidence access.
   - Backup and restore scripts for the DB and evidence, with a tested restore.
   - Locked dependency versions.
3. **Acceptance and demo.**
   - Playwright E2E tests for the main journeys.
   - A seed script with labelled demo data.
   - `documentation/demonstration/demo_script.md`.
   - A final README covering setup, run, test and limitations.
   - An **integration guide for the AI team** explaining how to send real events.

**Done when:**
- All suites pass.
- A restore has been demonstrated.
- A clean machine can follow the README.
- The full demo runs with mock events.
- Swapping the mock for the real AI engine requires no backend changes.

### 11.3 `PROGRESS.md` template

```markdown
# SmartDump AI (Full-Stack) — Progress

Current: Phase 1, Step 1.1

| Phase | Name | Status | Steps done | Notes |
|---|---|---|---|---|
| 1 | Foundation and database | NOT STARTED | – | |
| 2 | Backend core | NOT STARTED | – | |
| 3 | Review slice | NOT STARTED | – | |
| 4 | Incidents and municipal workflow | NOT STARTED | – | |
| 5 | Corporation Dashboard and Public PWA | NOT STARTED | – | |
| 6 | Monitoring, hardening, demo | NOT STARTED | – | |

Statuses: NOT STARTED · IN PROGRESS · BLOCKED (reason) · DONE

## Session log
### YYYY-MM-DD — Phase N, Step N.x
- Done:
- Tests (real results):
- Left:
- Assumptions made (also in ASSUMPTIONS.md):
- ADRs added or changed:
```

### 11.4 How to start

- **Full run:** "Read CLAUDE.md and build the entire project in run mode. Don't stop until all phases are done or blocked."
- **Resume after interruption:** "Read CLAUDE.md and PROGRESS.md. Resume run mode from the first unfinished step."
- **Final check only:** "Run the full test suite and give the §0.5 final report."

---

## 12. Testing

| Area | What to test |
|---|---|
| Backend | pytest: services, state machines, every endpoint including permission denials, migrations on a real PostGIS container |
| Contracts | Backend serializers and frontend types match `contracts/` |
| Security | RBAC matrix, CSRF, uploads, rate limits, evidence access, public leak tests, verifier ≠ submitter |
| Frontend | Vitest + Testing Library for components and forms |
| E2E | Playwright: review → incident → case → cleanup → verify → public update; citizen report → tracking lookup |

- Report real test results only.
- Never present mock or seeded data as real AI output.

---

## 13. Working rules for Claude

**Every new endpoint** needs:
- a schema;
- a permission check;
- an audit row, if it records a human decision;
- tests;
- an OpenAPI entry.

**Every new table** needs:
- an Alembic migration;
- an owner noted in `documentation/database/`;
- its indexes.

**Other rules:**
- Don't build anything inside `ai-engine/`.
- Add dependencies only with a reason, and pin them.
- Prefer clear, explainable code.
- Update the README when setup or run commands change.
- If code would contradict an accepted ADR, don't silently diverge. Follow the ADR, log the conflict in `ASSUMPTIONS.md`, and propose a superseding ADR for the team.

**ADR template** (`documentation/architecture/adr/ADR-XXX-title.md`): ID, Title, Context, Decision, Alternatives, Consequences, Dependencies, Status, Date, Owner. The next number is **ADR-192**.

---

## 14. Commands (fill in as they're created)

```bash
docker compose -f infrastructure/compose/db.yml up -d
cd backend && pip install -r requirements.txt && alembic upgrade head
flask --app app run --debug
python -m tools.mock_ai_client send --template suspected_dumping
cd frontend/ai-review && npm install && npm run dev
pytest backend/tests && npm --prefix frontend/ai-review test
```
