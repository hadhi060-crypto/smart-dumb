"""Alembic environment. DB URL comes from DATABASE_URL (.env at repo root, git-ignored)."""
import os
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine, pool

import models  # noqa: F401  (registers all tables)
from models.base import Base

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
target_metadata = Base.metadata
URL = os.environ["DATABASE_URL"]


def include_object(obj, name, type_, reflected, compare_to):
    # PostGIS owns these; never manage them
    return not (type_ == "table" and name in {"spatial_ref_sys"})


def run_migrations_online() -> None:
    engine = create_engine(URL, poolclass=pool.NullPool)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, include_schemas=True,
                          include_object=include_object)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
