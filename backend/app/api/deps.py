"""Shared request dependencies."""

from collections.abc import Iterator
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_session_factory
from app.core.errors import AppError
from app.services.ingestion.storage import FileStorage
from app.services.preferences import Preferences, load_preferences


def get_session() -> Iterator[Session]:
    session = get_session_factory()()
    try:
        yield session
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def get_storage() -> FileStorage:
    return FileStorage()


SessionDep = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[FileStorage, Depends(get_storage)]


def get_preferences(session: SessionDep) -> Preferences:
    return load_preferences(session)


PreferencesDep = Annotated[Preferences, Depends(get_preferences)]


def get_zone(
    tz: Annotated[str, Query(max_length=64, description="IANA time zone used to group days.")] = "UTC",
) -> ZoneInfo:
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise AppError("Unknown time zone.", code="invalid_time_zone") from exc


ZoneDep = Annotated[ZoneInfo, Depends(get_zone)]
