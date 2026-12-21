"""Test fixtures. Uses the REAL PostGIS test database (TEST_DATABASE_URL), migrated with Alembic."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app import create_app  # noqa: E402
from database.session import new_session  # noqa: E402
from models import Base  # noqa: E402
from services import rbac_service  # noqa: E402
from support import BACKEND, PASSWORD, TEST_URL, Client, make_user  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _migrate():
    env = {**os.environ, "DATABASE_URL": TEST_URL}
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], cwd=BACKEND, env=env, check=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True)


@pytest.fixture()
def app(_migrate):
    app = create_app({"DATABASE_URL": TEST_URL, "SECRET_KEY": "test", "TESTING": True,
                      "RATELIMIT_ENABLED": False})
    yield app
    engine = create_engine(TEST_URL)
    tables = ", ".join(f'"{t.schema}"."{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as c:
        c.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    engine.dispose()


@pytest.fixture()
def seeded(app):
    with app.app_context(), new_session() as s:
        rbac_service.seed_rbac(s)
    return app


@pytest.fixture()
def client_for(seeded):
    def _make(email, roles):
        make_user(seeded, email, roles)
        c = Client(seeded)
        assert c.login(email).status_code == 200
        return c
    return _make
