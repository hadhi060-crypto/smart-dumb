from flask import current_app, g, make_response
from flask_smorest import Blueprint

from database.session import get_session
from extensions import limiter
from repositories import identity as repo
from schemas.identity import LoginSchema, MeSchema
from security.rbac import require_auth
from services import auth_service

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth", description="Login, logout, current user")


def _me(user, permissions, csrf):
    s = get_session()
    return {"user": {"id": user.id, "email": user.email, "display_name": user.display_name,
                     "is_active": user.is_active, "roles": repo.role_names_for(s, user.id),
                     "created_at": user.created_at, "last_login_at": user.last_login_at},
            "permissions": sorted(permissions), "csrf_token": csrf}


@bp.route("/login", methods=["POST"])
@limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT"])
@bp.arguments(LoginSchema)
@bp.response(200, MeSchema)
def login(data):
    """Create a session. Sets an HttpOnly cookie; the response carries the CSRF token for later writes."""
    s = get_session()
    token, row, user = auth_service.login(s, data["email"], data["password"])
    perms = repo.permission_codes_for(s, user.id)
    resp = make_response(MeSchema().dump(_me(user, perms, row.csrf_token)), 200)
    resp.set_cookie(current_app.config["SESSION_COOKIE_NAME"], token, httponly=True, samesite="Strict",
                    secure=current_app.config["SESSION_COOKIE_SECURE"],
                    max_age=current_app.config["SESSION_LIFETIME_MINUTES"] * 60)
    return resp


@bp.route("/logout", methods=["POST"])
@require_auth
@bp.response(204)
def logout():
    auth_service.logout(get_session(), g.user, g.user_session)


@bp.route("/me")
@require_auth
@bp.response(200, MeSchema)
def me():
    return _me(g.user, g.permissions, g.user_session.csrf_token)
