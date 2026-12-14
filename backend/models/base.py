"""Declarative base and shared column helpers. All PKs are UUIDs, all timestamps are UTC timestamptz."""
from __future__ import annotations

import datetime
import uuid

from sqlalchemy import DateTime, MetaData, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                         server_default=text("gen_random_uuid()"))


def uuid_fk(target: str, **kw) -> Mapped[uuid.UUID]:
    from sqlalchemy import ForeignKey
    return mapped_column(UUID(as_uuid=True), ForeignKey(target), **kw)


def created_col() -> Mapped[datetime.datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def updated_col() -> Mapped[datetime.datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(),
                         onupdate=func.now(), nullable=False)


def in_list(column: str, values: tuple[str, ...]) -> str:
    """SQL text for a CHECK constraint restricting a text column to known values."""
    return f"{column} IN ({', '.join(repr(v) for v in values)})"
