# SmartDump AI

AI-assisted waste monitoring and municipal incident management. Architecture, invariants and the phased plan are in
[CLAUDE.md](CLAUDE.md); current status in [PROGRESS.md](PROGRESS.md).

## Setup (Windows, no admin needed)
1. Python 3.11 venv: `py -3.11 -m venv .venv` then `.venv\Scripts\pip install -r backend\requirements.txt`
2. Database: `infrastructure\scripts\start_local_db.ps1` (see documentation/deployment/local-database.md), or Docker: `docker compose -f infrastructure/compose/db.yml up -d`
3. Copy `.env.example` to `.env` and fill in values (never commit `.env`).
4. `cd backend && ..\.venv\Scripts\alembic upgrade head`
5. First admin: `cd backend && ..\.venv\Scripts\flask --app app create-admin --email you@example.org`

## Run
- Backend: `cd backend && ..\.venv\Scripts\flask --app app run --debug` -> http://localhost:5000/api/v1/docs
- AI engine (needs torch CUDA, see ai-engine/requirements.txt): `cd ai-engine && ..\.venv\Scripts\python -m smartdump_ai.run --video <clip> --show`

## Test
`.venv\Scripts\python -m pytest` (backend + ai-engine; GPU tests skip if CUDA is unavailable)

## Known limitations
- Dev hardware is an RTX 2050 (4 GB): lighter model, lower FPS than the planned 8 GB target.
- COCO baseline weights have no waste class; "waste" detections from them are proxy classes for exercising the pipeline only.
- Docker Compose file is untested on this machine.
