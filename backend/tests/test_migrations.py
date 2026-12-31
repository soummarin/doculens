from alembic import command
from sqlalchemy import inspect

from app.core.database import get_engine
from tests.conftest import alembic_config

TABLES = {
    "documents",
    "document_pages",
    "processing_jobs",
    "extraction_results",
    "extracted_fields",
    "reviews",
    "audit_logs",
    "workspace_preferences",
    "worker_heartbeats",
}


def test_migrations_match_the_models_and_reverse(workspace) -> None:
    config = alembic_config()
    command.check(config)  # Fails if a model changed without a migration.
    assert set(inspect(get_engine()).get_table_names()) >= TABLES
    command.downgrade(config, "base")
    assert set(inspect(get_engine()).get_table_names()) == {"alembic_version"}
    command.upgrade(config, "head")
    assert set(inspect(get_engine()).get_table_names()) >= TABLES


def test_ready_check_fails_without_tables(workspace, api) -> None:
    command.downgrade(alembic_config(), "base")
    response = api.get("/api/v1/health/ready")
    assert response.status_code == 503 and response.json()["database"] is False
