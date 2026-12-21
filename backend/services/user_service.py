import uuid

from flask import current_app
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from middleware.errors import ApiError
from models import User
from repositories import identity as repo
from security import passwords
from services import audit


def _check_password(pw: str) -> None:
    n = current_app.config["MIN_PASSWORD_LENGTH"]
    if len(pw) < n:
        raise ApiError(422, "weak_password", f"Password must be at least {n} characters")


def _resolve_roles(s: Session, names: list[str]):
    roles = repo.get_roles_by_name(s, names)
    missing = set(names) - {r.name for r in roles}
    if missing:
        raise ApiError(422, "unknown_role", "Unknown role(s)", sorted(missing))
    return roles


def create_user(s: Session, actor_id: uuid.UUID | None, email: str, password: str,
                display_name: str, role_names: list[str]) -> User:
    _check_password(password)
    roles = _resolve_roles(s, role_names)
    user = User(email=email.strip().lower(), password_hash=passwords.hash_password(password),
                display_name=display_name.strip())
    s.add(user)
    try:
        s.flush()
    except IntegrityError:
        s.rollback()
        raise ApiError(409, "email_taken", "A user with this e-mail already exists")
    repo.replace_user_roles(s, user.id, roles)
    audit.record(s, action="admin.user_created", classification="admin", actor_id=actor_id,
                 entity_type="user", entity_id=user.id, details={"email": user.email, "roles": sorted(role_names)})
    s.commit()
    return user


def set_roles(s: Session, actor_id: uuid.UUID, user_id: uuid.UUID, role_names: list[str]) -> User:
    user = repo.get_user(s, user_id)
    if user is None:
        raise ApiError(404, "not_found", "User not found")
    roles = _resolve_roles(s, role_names)
    before = repo.role_names_for(s, user_id)
    if "administrator" in before and "administrator" not in role_names and user.is_active \
            and repo.count_active_admins(s) <= 1:
        raise ApiError(409, "last_admin", "Cannot remove the last active administrator")
    repo.replace_user_roles(s, user_id, roles)
    audit.record(s, action="admin.roles_changed", classification="admin", actor_id=actor_id,
                 entity_type="user", entity_id=user_id, details={"before": before, "after": sorted(role_names)})
    s.commit()
    return user


def set_active(s: Session, actor_id: uuid.UUID, user_id: uuid.UUID, active: bool) -> User:
    user = repo.get_user(s, user_id)
    if user is None:
        raise ApiError(404, "not_found", "User not found")
    if not active and "administrator" in repo.role_names_for(s, user_id) and repo.count_active_admins(s) <= 1:
        raise ApiError(409, "last_admin", "Cannot deactivate the last active administrator")
    user.is_active = active
    if not active:
        repo.revoke_user_sessions(s, user_id)
    audit.record(s, action="admin.user_activated" if active else "admin.user_deactivated",
                 classification="admin", actor_id=actor_id, entity_type="user", entity_id=user_id)
    s.commit()
    return user
