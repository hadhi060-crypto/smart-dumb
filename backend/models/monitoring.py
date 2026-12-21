from __future__ import annotations

import datetime
import uuid

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_col, in_list, updated_col, uuid_pk
from .enums import SOURCE_TYPES, ZONE_TYPES

S = "monitoring"


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = {"schema": S}
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    geom = mapped_column(Geometry("POINT", srid=4326, spatial_index=True), nullable=False)
    created_at: Mapped[datetime.datetime] = created_col()
    updated_at: Mapped[datetime.datetime] = updated_col()


class Camera(Base):
    __tablename__ = "cameras"
    __table_args__ = {"schema": S}
    id: Mapped[uuid.UUID] = uuid_pk()
    location_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(f"{S}.locations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    model: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    installed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB)  # supplementary only
    created_at: Mapped[datetime.datetime] = created_col()


class VideoSource(Base):
    __tablename__ = "video_sources"
    __table_args__ = (CheckConstraint(in_list("source_type", SOURCE_TYPES), name="source_type"),
                      {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    camera_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey(f"{S}.cameras.id"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    uri_ref: Mapped[str | None] = mapped_column(Text)  # env-var name or file path; never credentials
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime.datetime] = created_col()


class MonitoringZone(Base):
    __tablename__ = "monitoring_zones"
    __table_args__ = (CheckConstraint(in_list("zone_type", ZONE_TYPES), name="zone_type"), {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    location_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(f"{S}.locations.id"), nullable=False, index=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey(f"{S}.video_sources.id"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(32), nullable=False, default="monitoring")
    geom = mapped_column(Geometry("POLYGON", srid=4326, spatial_index=True))  # map-space polygon
    image_polygon: Mapped[list | None] = mapped_column(JSONB)  # pixel-space polygon for the AI engine
    created_at: Mapped[datetime.datetime] = created_col()
