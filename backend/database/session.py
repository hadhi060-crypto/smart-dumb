"""SQLAlchemy 2.0 engine + per-request session. Services own commit/rollback."""
from flask import Flask, current_app, g
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


def init_db(app: Flask) -> None:
    engine = create_engine(app.config["DATABASE_URL"], pool_pre_ping=True,
                           connect_args={"connect_timeout": 3})
    app.extensions["engine"] = engine
    app.extensions["session_factory"] = sessionmaker(engine, expire_on_commit=False)
    app.teardown_appcontext(_close_session)


def get_session() -> Session:
    if "db" not in g:
        g.db = current_app.extensions["session_factory"]()
    return g.db


def new_session() -> Session:
    """A session outside a request (CLI, tests)."""
    return current_app.extensions["session_factory"]()


def _close_session(exc: BaseException | None = None) -> None:
    session = g.pop("db", None)
    if session is not None:
        if exc is not None:
            session.rollback()
        session.close()
