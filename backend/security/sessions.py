"""Opaque server-side sessions. The cookie holds a random token; only its SHA-256 is stored (user_sessions)."""
import datetime
import hashlib
import secrets
import uuid

from sqlalchemy.orm import Session

from models import UserSession
from repositories import identity as repo


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(s: Session, user_id: uuid.UUID, lifetime_minutes: int, ip: str | None,
                   user_agent: str | None) -> tuple[str, UserSession]:
    token = secrets.token_urlsafe(32)
    row = UserSession(user_id=user_id, token_hash=_hash(token), csrf_token=secrets.token_urlsafe(24),
                      expires_at=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=lifetime_minutes),
                      ip_address=ip, user_agent=(user_agent or "")[:500])
    s.add(row)
    s.flush()
    return token, row


def lookup(s: Session, token: str) -> UserSession | None:
    row = repo.get_session_by_hash(s, _hash(token))
    if row is None or row.revoked_at is not None:
        return None
    if row.expires_at <= datetime.datetime.now(datetime.timezone.utc):
        return None
    return row
