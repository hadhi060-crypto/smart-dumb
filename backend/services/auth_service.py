import datetime

from flask import current_app, request
from sqlalchemy.orm import Session

from middleware.errors import ApiError
from repositories import identity as repo
from security import passwords, sessions
from services import audit


def login(s: Session, email: str, password: str):
    """Returns (raw_token, session_row, user). Both outcomes are audited."""
    email = email.strip().lower()
    user = repo.get_user_by_email(s, email)
    stored = user.password_hash if user else passwords.DUMMY_HASH
    ok = passwords.verify_password(stored, password) and user is not None and user.is_active
    if not ok:
        audit.record(s, action="auth.login_failed", classification="auth",
                     actor_id=user.id if user else None, details={"email": email})
        s.commit()
        raise ApiError(401, "invalid_credentials", "Invalid e-mail or password")
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(password)
    user.last_login_at = datetime.datetime.now(datetime.timezone.utc)
    token, row = sessions.create_session(s, user.id, current_app.config["SESSION_LIFETIME_MINUTES"],
                                         request.remote_addr, request.headers.get("User-Agent"))
    audit.record(s, action="auth.login", classification="auth", actor_id=user.id,
                 entity_type="user", entity_id=user.id)
    s.commit()
    return token, row, user


def logout(s: Session, user, session_row) -> None:
    session_row.revoked_at = datetime.datetime.now(datetime.timezone.utc)
    audit.record(s, action="auth.logout", classification="auth", actor_id=user.id,
                 entity_type="user", entity_id=user.id)
    s.commit()
