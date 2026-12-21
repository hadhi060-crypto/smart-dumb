"""Authentication + authorization decorators. Enforced SERVER-SIDE on every endpoint (INV-09)."""
import functools
import hmac

from flask import current_app, g, request

from database.session import get_session
from middleware.errors import ApiError
from repositories import identity as repo
from security import sessions

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _authenticate() -> None:
    """Populate g.user, g.user_session, g.permissions or raise 401. Enforces CSRF on unsafe methods."""
    token = request.cookies.get(current_app.config["SESSION_COOKIE_NAME"])
    if not token:
        raise ApiError(401, "not_authenticated", "Authentication required")
    s = get_session()
    us = sessions.lookup(s, token)
    if us is None:
        raise ApiError(401, "not_authenticated", "Session is invalid or expired")
    user = repo.get_user(s, us.user_id)
    if user is None or not user.is_active:
        raise ApiError(401, "not_authenticated", "Account is inactive")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(sent, us.csrf_token):
            raise ApiError(403, "csrf_failed", "Missing or invalid CSRF token")
    g.user, g.user_session = user, us
    g.permissions = repo.permission_codes_for(s, user.id)


def require_auth(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        _authenticate()
        return fn(*args, **kwargs)
    return wrapper


def require_permission(code: str):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            _authenticate()
            if code not in g.permissions:
                raise ApiError(403, "forbidden", f"Missing permission: {code}")
            return fn(*args, **kwargs)
        return wrapper
    return deco
