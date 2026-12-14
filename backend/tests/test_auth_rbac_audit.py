import uuid

import pytest
from sqlalchemy import select

from app import create_app
from support import PASSWORD, TEST_URL, Client, make_user
from database.session import new_session
from models import AuditLog, User, UserSession
from models.enums import ROLE_NAMES


def audit_actions(app):
    with app.app_context(), new_session() as s:
        return [a.action for a in s.scalars(select(AuditLog).order_by(AuditLog.created_at))]


# ---------- authentication ----------
def test_login_success_sets_httponly_cookie_and_returns_csrf(seeded):
    make_user(seeded, "a@x.org", ["administrator"])
    r = seeded.test_client().post("/api/v1/auth/login", json={"email": "a@x.org", "password": PASSWORD})
    assert r.status_code == 200
    body = r.get_json()
    assert body["csrf_token"] and "users.manage" in body["permissions"]
    cookie = r.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie


def test_password_is_argon2id_and_session_token_stored_hashed(seeded):
    make_user(seeded, "a@x.org", ["administrator"])
    c = Client(seeded)
    c.login("a@x.org")
    raw = c.http.get_cookie("sd_session").value
    with seeded.app_context(), new_session() as s:
        assert s.scalar(select(User)).password_hash.startswith("$argon2id$")
        us = s.scalar(select(UserSession))
        assert us.token_hash != raw and len(us.token_hash) == 64


def test_bad_password_and_unknown_user_give_same_401(seeded):
    make_user(seeded, "a@x.org", ["administrator"])
    c = seeded.test_client()
    r1 = c.post("/api/v1/auth/login", json={"email": "a@x.org", "password": "wrong-wrong-wrong"})
    r2 = c.post("/api/v1/auth/login", json={"email": "nobody@x.org", "password": "wrong-wrong-wrong"})
    assert r1.status_code == r2.status_code == 401
    assert r1.get_json() == r2.get_json()


def test_login_and_failed_login_are_audited(seeded):
    make_user(seeded, "a@x.org", ["administrator"])
    c = Client(seeded)
    c.login("a@x.org", "wrong-wrong-wrong")
    c.login("a@x.org")
    acts = audit_actions(seeded)
    assert "auth.login_failed" in acts and "auth.login" in acts


def test_logout_revokes_session_and_is_audited(client_for):
    c = client_for("a@x.org", ["administrator"])
    assert c.get("/api/v1/auth/me").status_code == 200
    assert c.post("/api/v1/auth/logout").status_code == 204
    assert c.get("/api/v1/auth/me").status_code == 401
    assert "auth.logout" in audit_actions(c.http.application)


def test_inactive_user_cannot_login(seeded):
    uid = make_user(seeded, "a@x.org", ["administrator"])
    make_user(seeded, "b@x.org", ["ai_reviewer"])
    admin = Client(seeded); admin.login("a@x.org")
    with seeded.app_context(), new_session() as s:
        other = s.scalar(select(User).where(User.email == "b@x.org")).id
    assert admin.put(f"/api/v1/users/{other}/active", {"is_active": False}).status_code == 200
    assert Client(seeded).login("b@x.org").status_code == 401


def test_login_rate_limit(seeded):
    app = create_app({"DATABASE_URL": TEST_URL, "SECRET_KEY": "t", "RATELIMIT_ENABLED": True,
                      "LOGIN_RATE_LIMIT": "3 per minute"})
    c = app.test_client()
    codes = [c.post("/api/v1/auth/login", json={"email": "z@x.org", "password": "wrong-wrong-wrong"}).status_code
             for _ in range(5)]
    assert codes[:3] == [401, 401, 401] and codes[3:] == [429, 429]


# ---------- CSRF ----------
def test_csrf_required_on_state_changing_requests(client_for):
    c = client_for("a@x.org", ["administrator"])
    body = {"email": "n@x.org", "password": PASSWORD, "display_name": "N", "roles": ["citizen"]}
    r = c.post("/api/v1/users", body, csrf=False)
    assert r.status_code == 403 and r.get_json()["error"]["code"] == "csrf_failed"
    assert c.post("/api/v1/users", body).status_code == 201


# ---------- RBAC matrix: a denial case for EVERY role ----------
ADMIN_ENDPOINTS = [("get", "/api/v1/users", None), ("post", "/api/v1/users", {"email": "q@x.org", "password": PASSWORD, "display_name": "Q", "roles": ["citizen"]}),
                   ("get", "/api/v1/roles", None), ("put", f"/api/v1/users/{uuid.uuid4()}/roles", {"roles": ["citizen"]}),
                   ("put", f"/api/v1/users/{uuid.uuid4()}/active", {"is_active": False})]


def _call(c, method, url, body):
    return getattr(c, method)(url, body) if method != "get" else c.get(url)


@pytest.mark.parametrize("role", [r for r in ROLE_NAMES if r != "administrator"])
def test_non_admin_roles_are_denied_admin_endpoints(client_for, role):
    c = client_for(f"{role}@x.org", [role])
    for method, url, body in ADMIN_ENDPOINTS:
        assert _call(c, method, url, body).status_code == 403, (role, method, url)


def test_anonymous_gets_401_everywhere(seeded):
    c = Client(seeded)
    for method, url, body in ADMIN_ENDPOINTS + [("get", "/api/v1/auth/me", None)]:
        assert _call(c, method, url, body).status_code == 401, (method, url)


def test_administrator_is_allowed(client_for):
    c = client_for("a@x.org", ["administrator"])
    assert c.get("/api/v1/users").status_code == 200
    assert c.get("/api/v1/roles").status_code == 200


def test_ai_client_role_has_only_ingestion_and_health_permissions(client_for):
    c = client_for("ai@x.org", ["ai_system_client"])
    assert sorted(c.get("/api/v1/auth/me").get_json()["permissions"]) == ["ai.health", "ai.ingest"]


# ---------- audit of role changes ----------
def test_role_change_is_audited_with_before_and_after(client_for):
    c = client_for("a@x.org", ["administrator"])
    uid = c.post("/api/v1/users", {"email": "n@x.org", "password": PASSWORD, "display_name": "N", "roles": ["citizen"]}).get_json()["id"]
    assert c.put(f"/api/v1/users/{uid}/roles", {"roles": ["ai_reviewer"]}).status_code == 200
    with c.http.application.app_context(), new_session() as s:
        row = s.scalar(select(AuditLog).where(AuditLog.action == "admin.roles_changed"))
        assert row.details == {"before": ["citizen"], "after": ["ai_reviewer"]}
        assert str(row.entity_id) == uid and row.actor_id is not None and row.request_id


def test_cannot_remove_last_administrator(client_for):
    c = client_for("a@x.org", ["administrator"])
    me = c.get("/api/v1/auth/me").get_json()["user"]["id"]
    r = c.put(f"/api/v1/users/{me}/roles", {"roles": ["citizen"]})
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "last_admin"


def test_unknown_role_and_weak_password_rejected(client_for):
    c = client_for("a@x.org", ["administrator"])
    assert c.post("/api/v1/users", {"email": "n@x.org", "password": PASSWORD, "display_name": "N", "roles": ["wizard"]}).status_code == 422
    assert c.post("/api/v1/users", {"email": "n@x.org", "password": "short", "display_name": "N", "roles": ["citizen"]}).status_code == 422
