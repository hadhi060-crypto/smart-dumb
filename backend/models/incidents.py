from __future__ import annotations

import datetime
import uuid

from geoalchemy2 import Geometry
from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_col, in_list, updated_col, uuid_pk
from .enums import INCIDENT_STATUS, REPORT_STATUS

S = "incidents"


def _fk(target: str, **kw):
    return mapped_column(UUID(as_uuid=True), ForeignKey(target), **kw)


class Incident(Base):
    """INV-03/04: separate from AI events and from municipal cases."""
    __tablename__ = "incidents"
    __table_args__ = (CheckConstraint(in_list("status", INCIDENT_STATUS), name="status"), {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open", index=True)
    location_id: Mapped[uuid.UUID | None] = _fk("monitoring.locations.id")
    zone_id: Mapped[uuid.UUID | None] = _fk("monitoring.monitoring_zones.id")
    geom = mapped_column(Geometry("POINT", srid=4326, spatial_index=True))
    priority: Mapped[int] = mapped_column(nullable=False, default=3)
    first_event_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    last_event_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime.datetime] = created_col()
    updated_at: Mapped[datetime.datetime] = updated_col()


class IncidentEvent(Base):
    __tablename__ = "incident_events"
    __table_args__ = {"schema": S}
    incident_id: Mapped[uuid.UUID] = _fk(f"{S}.incidents.id", primary_key=True)
    event_id: Mapped[uuid.UUID] = _fk("intelligence.ai_events.id", primary_key=True)
    linked_at: Mapped[datetime.datetime] = created_col()


class CitizenReport(Base):
    __tablename__ = "citizen_reports"
    __table_args__ = (CheckConstraint(in_list("status", REPORT_STATUS), name="status"), {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    tracking_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    geom = mapped_column(Geometry("POINT", srid=4326, spatial_index=True), nullable=False)
    reporter_contact: Mapped[str | None] = mapped_column(Text)  # RESTRICTED: never in public projection
    reporter_user_id: Mapped[uuid.UUID | None] = _fk("identity.users.id")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="received")
    merged_into_id: Mapped[uuid.UUID | None] = _fk(f"{S}.citizen_reports.id")
    created_at: Mapped[datetime.datetime] = created_col()


class IncidentReport(Base):
    __tablename__ = "incident_reports"
    __table_args__ = {"schema": S}
    incident_id: Mapped[uuid.UUID] = _fk(f"{S}.incidents.id", primary_key=True)
    report_id: Mapped[uuid.UUID] = _fk(f"{S}.citizen_reports.id", primary_key=True)
    linked_at: Mapped[datetime.datetime] = created_col()


class ReportEvidence(Base):
    __tablename__ = "report_evidence"
    __table_args__ = {"schema": S}
    report_id: Mapped[uuid.UUID] = _fk(f"{S}.citizen_reports.id", primary_key=True)
    asset_id: Mapped[uuid.UUID] = _fk("intelligence.evidence_assets.id", primary_key=True)


class IncidentHistory(Base):
    __tablename__ = "incident_history"
    __table_args__ = {"schema": S}
    id: Mapped[uuid.UUID] = uuid_pk()
    incident_id: Mapped[uuid.UUID] = _fk(f"{S}.incidents.id", nullable=False, index=True)
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = _fk("identity.users.id")
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime.datetime] = created_col()
