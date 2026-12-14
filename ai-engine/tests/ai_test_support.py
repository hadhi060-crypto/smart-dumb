"""Constants shared by the AI-engine tests (kept out of conftest.py so it cannot clash with backend/tests/conftest.py)."""
import datetime
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
T0 = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
