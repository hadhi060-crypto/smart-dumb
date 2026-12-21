"""DB access for identity tables. Blueprints never query the DB directly."""
import datetime
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from models import Permission, Role, RolePermission, User, UserRole, UserSession


def get_user_by_email(s: Session, email: str) -> User | None:
    return s.scalar(select(User).where(User.email == email.lower()))


def get_user(s: Session, user_id: uuid.UUID) -> User | None:
    return s.get(User, user_id)


def list_users(s: Session) -> list[User]:
    return list(s.scalars(select(User).order_by(User.created_at)))


def role_names_for(s: Session, user_id: uuid.UUID) -> list[str]:
    q = select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    return sorted(s.scalars(q))


def permission_codes_for(s: Session, user_id: uuid.UUID) -> set[str]:
    q = (select(Permission.code)
         .join(RolePermission, RolePermission.permission_id == Permission.id)
         .join(UserRole, UserRole.role_id == RolePermission.role_id)
         .where(UserRole.user_id == user_id))
    return set(s.scalars(q))


def get_roles_by_name(s: Session, names: list[str]) -> list[Role]:
    return list(s.scalars(select(Role).where(Role.name.in_(names))))


def list_roles(s: Session) -> list[Role]:
    return list(s.scalars(select(Role).order_by(Role.name)))


def replace_user_roles(s: Session, user_id: uuid.UUID, roles: list[Role]) -> None:
    s.execute(delete(UserRole).where(UserRole.user_id == user_id))
    for r in roles:
        s.add(UserRole(user_id=user_id, role_id=r.id))
    s.flush()


def count_active_admins(s: Session) -> int:
    q = (select(User.id).join(UserRole, UserRole.user_id == User.id).join(Role, Role.id == UserRole.role_id)
         .where(Role.name == "administrator", User.is_active.is_(True)))
    return len(list(s.scalars(q)))


def get_session_by_hash(s: Session, token_hash: str) -> UserSession | None:
    return s.scalar(select(UserSession).where(UserSession.token_hash == token_hash))


def revoke_user_sessions(s: Session, user_id: uuid.UUID) -> None:
    now = datetime.datetime.now(datetime.timezone.utc)
    for us in s.scalars(select(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))):
        us.revoked_at = now
