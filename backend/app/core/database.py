"""Engine, sessions and column types that behave the same on SQLite and PostgreSQL."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import lru_cache

from sqlalchemy import DateTime, Engine, MetaData, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from app.core.config import get_settings

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class UTCDateTime(TypeDecorator[datetime]):
    """Always store UTC and always return timezone-aware values (SQLite drops the zone)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: object) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetimes are not allowed; use utcnow().")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: object) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def utcnow() -> datetime:
    return datetime.now(UTC)


BUSY_TIMEOUT_MS = 15_000


def _to_json(value: object) -> str:
    # Written as ordinary characters, so that accented and Arabic values can be found by search.
    return json.dumps(value, ensure_ascii=False)


def _lower(text: str | None) -> str | None:
    return text.lower() if isinstance(text, str) else text


def build_engine(url: str, *, read_only: bool = False) -> Engine:
    """With ``read_only`` the database itself refuses every change, whatever the code above it does."""
    if not url.startswith("sqlite"):
        options = {"postgresql_readonly": True} if read_only else {}
        return create_engine(url, pool_pre_ping=True, json_serializer=_to_json, execution_options=options)

    engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15}, json_serializer=_to_json)

    @event.listens_for(engine, "connect")
    def _configure_sqlite(connection, _record) -> None:
        # SQLite's own lower() knows only A to Z, so "É" would not match "é".
        connection.create_function("lower", 1, _lower, deterministic=True)
        cursor = connection.cursor()
        # WAL lets the API keep reading while the worker writes.
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        # Deleted rows are overwritten with zeros instead of being left in the free pages of the file.
        cursor.execute("PRAGMA secure_delete=ON")
        if read_only:
            cursor.execute("PRAGMA query_only=ON")
        cursor.close()

    return engine


def forget_deleted(engine: Engine) -> None:
    """Empty SQLite's journal, where the text of deleted documents would otherwise stay readable.

    Call it after the deletion has been committed. When something else is using the database at
    that moment this gives up after a second: the next deletion, or stopping DocuLens, does it.
    """
    if engine.dialect.name != "sqlite":
        return
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql("PRAGMA busy_timeout=1000")
        try:
            connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)").close()
        finally:
            connection.exec_driver_sql(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    settings.ensure_directories()
    return build_engine(settings.sqlalchemy_url)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    """One transaction: commit on success, roll back on any error."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
