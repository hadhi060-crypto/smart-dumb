"""Shared helpers for backend tests. Lives outside conftest.py so its name cannot clash with ai-engine/tests/conftest.py."""
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND.parent / ".env")
TEST_URL = os.environ["TEST_DATABASE_URL"]

from database.session import new_session  # noqa: E402
from services import rbac_service, user_service  # noqa: E402

PASSWORD = "correct-horse-battery"


def make_user(app, email, roles, password=PASSWORD):
    with app.app_context(), new_session() as s:
        rbac_service.seed_rbac(s)
        return user_service.create_user(s, None, email, password, email.split("@")[0], roles).id


class Client:
    """Test client that logs in and sends the CSRF header automatically."""
    def __init__(self, app):
        self.http = app.test_client()
        self.csrf = None

    def login(self, email, password=PASSWORD):
        r = self.http.post("/api/v1/auth/login", json={"email": email, "password": password})
        if r.status_code == 200:
            self.csrf = r.get_json()["csrf_token"]
        return r

    def _h(self, csrf):
        return {"X-CSRF-Token": self.csrf} if (csrf and self.csrf) else {}

    def get(self, url):
        return self.http.get(url)

    def post(self, url, json=None, csrf=True):
        return self.http.post(url, json=json, headers=self._h(csrf))

    def put(self, url, json=None, csrf=True):
        return self.http.put(url, json=json, headers=self._h(csrf))
