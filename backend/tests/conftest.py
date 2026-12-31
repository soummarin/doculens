import io
import os
import shutil
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import Session

from app.core import config, database
from app.services.ocr.engine import check_ocr
from tests import factories

BACKEND = Path(__file__).resolve().parents[1]
SAMPLES = BACKEND.parent / "samples" / "documents"


# The suite runs on SQLite. Set this to a PostgreSQL server address to run the same tests there:
#   DOCULENS_TEST_POSTGRES=postgresql+psycopg://user@127.0.0.1:5432/postgres
# Databases named doculens_test_* are created on that server and removed again.
POSTGRES = os.environ.get("DOCULENS_TEST_POSTGRES")
TEMPLATE = f"doculens_test_{uuid.uuid4().hex[:8]}"


def _on_server(statement: str) -> None:
    engine = create_engine(POSTGRES, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(text(statement))
    engine.dispose()


def _postgres_url(name: str) -> str:
    return make_url(POSTGRES).set(database=name).render_as_string(hide_password=False)


def alembic_config() -> Config:
    return Config(str(BACKEND / "alembic.ini"))


def _reset_caches() -> None:
    if database.get_engine.cache_info().currsize:
        database.get_engine().dispose()
    for cached in (config.get_settings, database.get_engine, database.get_session_factory):
        cached.cache_clear()


@pytest.fixture(scope="session")
def migrated_database(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """Run the real migrations once, then hand every test its own copy."""
    directory = tmp_path_factory.mktemp("template")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DOCULENS_DATA_DIR", str(directory))
        if POSTGRES:
            _on_server(f"CREATE DATABASE {TEMPLATE}")
            patch.setenv("DOCULENS_DATABASE_URL", _postgres_url(TEMPLATE))
        _reset_caches()
        command.upgrade(alembic_config(), "head")
        _reset_caches()
    yield directory / "doculens.db"
    if POSTGRES:
        _on_server(f"DROP DATABASE {TEMPLATE}")


@pytest.fixture
def workspace(tmp_path: Path, migrated_database: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    data = tmp_path / "data"
    data.mkdir()
    copy = f"{TEMPLATE}_{uuid.uuid4().hex[:8]}"
    if POSTGRES:
        _on_server(f"CREATE DATABASE {copy} TEMPLATE {TEMPLATE}")
        monkeypatch.setenv("DOCULENS_DATABASE_URL", _postgres_url(copy))
    else:
        shutil.copy(migrated_database, data / "doculens.db")
    monkeypatch.setenv("DOCULENS_DATA_DIR", str(data))
    monkeypatch.setenv("DOCULENS_ENVIRONMENT", "test")
    # Results must not depend on whether the optional photo reader is installed. Its own tests switch it on.
    monkeypatch.setenv("DOCULENS_PHOTO_OCR", "off")
    monkeypatch.setenv("DOCULENS_FRONTEND_DIST", str(tmp_path / "no-frontend"))
    # Nothing listens here, so tests never depend on a model being installed.
    monkeypatch.setenv("DOCULENS_OLLAMA_URL", "http://127.0.0.1:9")
    _reset_caches()
    yield data
    _reset_caches()
    if POSTGRES:
        _on_server(f"DROP DATABASE {copy} WITH (FORCE)")


@pytest.fixture
def session(workspace: Path) -> Iterator[Session]:
    with database.get_session_factory()() as open_session:
        yield open_session


@pytest.fixture
def api(workspace: Path) -> Iterator[TestClient]:
    from app.main import create_app

    with TestClient(create_app(), base_url="http://localhost") as client:
        yield client


@pytest.fixture
def work(workspace: Path) -> Callable[[], int]:
    """Run the worker until the queue is empty and return how many jobs it took."""
    from app.workers.runner import Worker

    def run() -> int:
        worker, count = Worker(), 0
        while worker.run_once():
            count += 1
        return count

    return run


@pytest.fixture
def upload(api: TestClient) -> Callable[..., dict]:
    def send(content: bytes, name: str = "document.pdf", mime: str = "application/pdf", **form: str) -> dict:
        response = api.post("/api/v1/documents", files={"files": (name, io.BytesIO(content), mime)}, data=form)
        body = response.json()
        assert response.status_code == 201, body
        return body["accepted"][0]["document"]

    return send


@pytest.fixture
def processed(upload: Callable[..., dict], work: Callable[[], int], api: TestClient) -> Callable[..., dict]:
    """Upload, process and return the review workspace."""

    def run(content: bytes | None = None, name: str = "invoice.pdf", **form: str) -> dict:
        document = upload(
            content or (SAMPLES / "invoice-halden-pryce.pdf").read_bytes(), name, "application/octet-stream", **form
        )
        work()
        return api.get(f"/api/v1/review/{document['id']}").json()

    return run


@pytest.fixture
def invoice_bytes() -> bytes:
    return factories.canadian_invoice()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    status = check_ocr()
    if status.available and {"eng", "fra", "ara"} <= set(status.languages):
        return
    skip = pytest.mark.skip(reason="Tesseract with English, French and Arabic is not installed")
    for item in items:
        if "ocr" in item.keywords:
            item.add_marker(skip)
