import uuid

from flask import g
from flask_smorest import Blueprint

from database.session import get_session
from repositories import identity as repo
from schemas.identity import (ActiveUpdateSchema, RoleSchema, RolesUpdateSchema, UserCreateSchema,
                              UserSchema)
from security.rbac import require_permission
from services import user_service

bp = Blueprint("users", __name__, url_prefix="/api/v1", description="Account administration")


def _dump(u):
    return {"id": u.id, "email": u.email, "display_name": u.display_name, "is_active": u.is_active,
            "roles": repo.role_names_for(get_session(), u.id), "created_at": u.created_at,
            "last_login_at": u.last_login_at}


@bp.route("/users")
@require_permission("users.manage")
@bp.response(200, UserSchema(many=True))
def list_users():
    return [_dump(u) for u in repo.list_users(get_session())]


@bp.route("/users", methods=["POST"])
@require_permission("users.manage")
@bp.arguments(UserCreateSchema)
@bp.response(201, UserSchema)
def create_user(data):
    u = user_service.create_user(get_session(), g.user.id, data["email"], data["password"],
                                 data["display_name"], data["roles"])
    return _dump(u)


@bp.route("/users/<uuid:user_id>/roles", methods=["PUT"])
@require_permission("users.manage")
@bp.arguments(RolesUpdateSchema)
@bp.response(200, UserSchema)
def set_roles(data, user_id: uuid.UUID):
    return _dump(user_service.set_roles(get_session(), g.user.id, user_id, data["roles"]))


@bp.route("/users/<uuid:user_id>/active", methods=["PUT"])
@require_permission("users.manage")
@bp.arguments(ActiveUpdateSchema)
@bp.response(200, UserSchema)
def set_active(data, user_id: uuid.UUID):
    return _dump(user_service.set_active(get_session(), g.user.id, user_id, data["is_active"]))


@bp.route("/roles")
@require_permission("users.manage")
@bp.response(200, RoleSchema(many=True))
def list_roles():
    return [{"name": r.name, "description": r.description} for r in repo.list_roles(get_session())]
