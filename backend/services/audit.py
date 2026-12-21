"""audit.record(): writes an audit row inside the CALLER's transaction (INV-14).
It never commits; if the caller's transaction rolls back, the audit row rolls back with the decision."""
import uuid

from flask import g, has_request_context, request
from sqlalchemy.orm import Session

from models import AuditLog


def record(session: Session, *, action: str, classification: str, actor_id: uuid.UUID | None = None,
           actor_label: str | None = None, entity_type: str | None = None,
           entity_id: uuid.UUID | None = None, details: dict | None = None) -> AuditLog:
    ip = request_id = None
    if has_request_context():
        ip = request.remote_addr
        request_id = g.get("request_id")
    row = AuditLog(actor_id=actor_id, actor_label=actor_label, action=action, classification=classification,
                   entity_type=entity_type, entity_id=entity_id, details=details, ip_address=ip,
                   request_id=request_id)
    session.add(row)
    return row
