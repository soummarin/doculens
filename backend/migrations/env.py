"""Alembic environment. The database address always comes from the application settings."""

from alembic import context

from app import models  # noqa: F401  (registers the tables)
from app.core.config import get_settings
from app.core.database import Base, UTCDateTime, build_engine

settings = get_settings()
target_metadata = Base.metadata


def render_item(type_: str, obj: object, _context: object) -> str | bool:
    """Keep migrations independent from application code."""
    return "sa.DateTime(timezone=True)" if type_ == "type" and isinstance(obj, UTCDateTime) else False


def run() -> None:
    url = context.get_x_argument(as_dictionary=True).get("url") or settings.sqlalchemy_url
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=target_metadata, literal_binds=True, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
        return

    settings.ensure_directories()
    engine = build_engine(url)
    with engine.connect() as connection:
        # Batch mode rebuilds tables, which is how SQLite supports ALTER.
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
            render_item=render_item,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run()
