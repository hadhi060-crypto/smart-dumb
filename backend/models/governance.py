from __future__ import annotations

import datetime
import uuid

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_col, in_list, uuid_pk
from .enums import AUDIT_CLASSES, HEALTH_STATUS

S = "governance"


class AuditLog(Base):
    """INV-14: written in the same transaction as the decision it records. Never cascaded or hard-deleted."""
    __tablename__ = "audit_logs"
    __table_args__ = (CheckConstraint(in_list("classification", AUDIT_CLASSES), name="classification"),
                      {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("identity.users.id"), index=True)
    actor_label: Mapped[str | None] = mapped_column(String(200))  # e.g. AI client id when no user
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    classification: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    details: Mapped[dict | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(INET)
    request_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime.datetime] = created_col()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = {"schema": S}
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("identity.users.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSONB)
    read_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime.datetime] = created_col()


class SystemHealth(Base):
    """INV-11: outages and gaps are recorded explicitly (status 'gap'), never as zero-event periods."""
    __tablename__ = "system_health"
    __table_args__ = (CheckConstraint(in_list("status", HEALTH_STATUS), name="status"), {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    component: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("monitoring.video_sources.id"))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
    period_start: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime.datetime] = created_col()
