from __future__ import annotations

import datetime
import uuid

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_col, in_list, updated_col, uuid_pk
from .enums import ASSIGNMENT_STATUS, CASE_STATUS, VERIFICATION_OUTCOMES

S = "operations"


def _fk(target: str, **kw):
    return mapped_column(UUID(as_uuid=True), ForeignKey(target), **kw)


class MunicipalCase(Base):
    __tablename__ = "municipal_cases"
    __table_args__ = (CheckConstraint(in_list("status", CASE_STATUS), name="status"), {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    incident_id: Mapped[uuid.UUID] = _fk("incidents.incidents.id", nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created", index=True)
    created_by: Mapped[uuid.UUID] = _fk("identity.users.id", nullable=False)
    created_at: Mapped[datetime.datetime] = created_col()
    updated_at: Mapped[datetime.datetime] = updated_col()


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (CheckConstraint(in_list("status", ASSIGNMENT_STATUS), name="status"), {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    case_id: Mapped[uuid.UUID] = _fk(f"{S}.municipal_cases.id", nullable=False, index=True)
    assigned_to: Mapped[uuid.UUID] = _fk("identity.users.id", nullable=False)
    assigned_by: Mapped[uuid.UUID] = _fk("identity.users.id", nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    due_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime.datetime] = created_col()


class CleanupSubmission(Base):
    """INV-05: a submission is a claim, not a verified resolution."""
    __tablename__ = "cleanup_submissions"
    __table_args__ = (UniqueConstraint("id", "submitted_by", name="id_submitted_by"), {"schema": S})
    id: Mapped[uuid.UUID] = uuid_pk()
    case_id: Mapped[uuid.UUID] = _fk(f"{S}.municipal_cases.id", nullable=False, index=True)
    assignment_id: Mapped[uuid.UUID | None] = _fk(f"{S}.assignments.id")
    submitted_by: Mapped[uuid.UUID] = _fk("identity.users.id", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime.datetime] = created_col()


class VerificationRecord(Base):
    """INV-15: verified_by <> submitted_by, enforced by CHECK + composite FK to the submission."""
    __tablename__ = "verification_records"
    __table_args__ = (
        ForeignKeyConstraint(["submission_id", "submitted_by"],
                             [f"{S}.cleanup_submissions.id", f"{S}.cleanup_submissions.submitted_by"],
                             name="fk_verification_submission_submitter"),
        CheckConstraint("verified_by <> submitted_by", name="verifier_not_submitter"),
        CheckConstraint(in_list("outcome", VERIFICATION_OUTCOMES), name="outcome"),
        {"schema": S},
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    submission_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    submitted_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    verified_by: Mapped[uuid.UUID] = _fk("identity.users.id", nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime.datetime] = created_col()


class CleanupEvidence(Base):
    __tablename__ = "cleanup_evidence"
    __table_args__ = {"schema": S}
    submission_id: Mapped[uuid.UUID] = _fk(f"{S}.cleanup_submissions.id", primary_key=True)
    asset_id: Mapped[uuid.UUID] = _fk("intelligence.evidence_assets.id", primary_key=True)
