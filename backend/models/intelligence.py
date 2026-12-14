from __future__ import annotations

import datetime
import uuid

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_col, in_list, uuid_pk
from .enums import AI_EVENT_STATUS, EVENT_TYPES, EVIDENCE_KINDS, REVIEW_DECISIONS, RUN_STATUS, SOURCE_TYPES

S = "intelligence"


def _fk(target: str, **kw):
    return mapped_column(UUID(as_uuid=True), ForeignKey(target), **kw)


class AiModel(Base):
    __tablename__ = "models"
    __table_args__ = {"schema": S}
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    weights_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    task: Mapped[str] = mapped_column(String(64), nullable=False, default="detection")
    created_at: Mapped[datetime.datetime] = created_col()


class ProcessingRun(Base):
    __tablename__ = "processing_runs"
    __table_args__ = (CheckConstraint(in_list("source_type", SOURCE_TYPES), name="source_type"),
                      CheckConstraint(in_list("status", RUN_STATUS), name="status"),
                      {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    source_id: Mapped[uuid.UUID] = _fk("monitoring.video_sources.id", nullable=False, index=True)
    model_id: Mapped[uuid.UUID] = _fk(f"{S}.models.id", nullable=False)  # each run uses one model
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # INV-12
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    started_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    avg_fps: Mapped[float | None] = mapped_column(Float)
    config: Mapped[dict | None] = mapped_column(JSONB)


class ObjectTrack(Base):
    """Summary of a tracker track (INV-01: a detection is not a track)."""
    __tablename__ = "object_tracks"
    __table_args__ = {"schema": S}
    id: Mapped[uuid.UUID] = uuid_pk()
    run_id: Mapped[uuid.UUID] = _fk(f"{S}.processing_runs.id", nullable=False, index=True)
    track_key: Mapped[int] = mapped_column(BigInteger, nullable=False)
    class_name: Mapped[str] = mapped_column(String(64), nullable=False)
    first_seen_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    zone_id: Mapped[uuid.UUID | None] = _fk("monitoring.monitoring_zones.id")
    summary: Mapped[dict | None] = mapped_column(JSONB)


class AiObservation(Base):
    __tablename__ = "ai_observations"
    __table_args__ = {"schema": S}
    id: Mapped[uuid.UUID] = uuid_pk()
    run_id: Mapped[uuid.UUID] = _fk(f"{S}.processing_runs.id", nullable=False, index=True)
    track_id: Mapped[uuid.UUID | None] = _fk(f"{S}.object_tracks.id", index=True)
    observed_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    class_name: Mapped[str] = mapped_column(String(64), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)  # INV-06: model score
    bbox: Mapped[list | None] = mapped_column(JSONB)


class AiEvent(Base):
    __tablename__ = "ai_events"
    __table_args__ = (CheckConstraint(in_list("event_type", EVENT_TYPES), name="event_type"),
                      CheckConstraint(in_list("status", AI_EVENT_STATUS), name="status"),
                      CheckConstraint(in_list("source_type", SOURCE_TYPES), name="source_type"),
                      CheckConstraint("score >= 0 AND score <= 1", name="score_range"),
                      {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    idempotency_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True, nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    run_id: Mapped[uuid.UUID] = _fk(f"{S}.processing_runs.id", nullable=False, index=True)
    source_id: Mapped[uuid.UUID] = _fk("monitoring.video_sources.id", nullable=False, index=True)
    model_id: Mapped[uuid.UUID] = _fk(f"{S}.models.id", nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review", index=True)
    started_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    zone_id: Mapped[uuid.UUID | None] = _fk("monitoring.monitoring_zones.id")
    score: Mapped[float] = mapped_column(Float, nullable=False)
    reasoning: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    track_refs: Mapped[list | None] = mapped_column(JSONB)
    evidence_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_manual: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # honesty rule
    received_at: Mapped[datetime.datetime] = created_col()


class EvidenceAsset(Base):
    __tablename__ = "evidence_assets"
    __table_args__ = (CheckConstraint(in_list("kind", EVIDENCE_KINDS), name="kind"), {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    relative_path: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(100))
    captured_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime.datetime] = created_col()


class EventEvidence(Base):
    __tablename__ = "event_evidence"
    __table_args__ = {"schema": S}
    event_id: Mapped[uuid.UUID] = _fk(f"{S}.ai_events.id", primary_key=True)
    asset_id: Mapped[uuid.UUID] = _fk(f"{S}.evidence_assets.id", primary_key=True)


class EventReview(Base):
    __tablename__ = "event_reviews"
    __table_args__ = (CheckConstraint(in_list("decision", REVIEW_DECISIONS), name="decision"),
                      {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    event_id: Mapped[uuid.UUID] = _fk(f"{S}.ai_events.id", nullable=False, index=True)
    reviewer_id: Mapped[uuid.UUID] = _fk("identity.users.id", nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = created_col()
