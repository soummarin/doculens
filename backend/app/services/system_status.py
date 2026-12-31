"""Live checks behind the System status page. Nothing is assumed to be healthy."""

import logging
from datetime import timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import __version__
from app.core.config import get_settings
from app.core.database import utcnow
from app.models import Document, ProcessingJob, WorkerHeartbeat
from app.models.enums import JobStatus
from app.schemas.settings import CheckResult, LanguagePack, LocalModelInfo, StorageUsage, SystemStatus
from app.services.ingestion.storage import FileStorage, total_size
from app.services.local_llm.client import OllamaClient
from app.services.ocr.engine import LANGUAGES, check_ocr
from app.services.ocr.photo import check_photo_reader
from app.services.preferences import Preferences

logger = logging.getLogger("doculens.status")


def check_database(session: Session) -> CheckResult:
    settings = get_settings()
    kind = "SQLite" if settings.sqlalchemy_url.startswith("sqlite") else "PostgreSQL"
    try:
        session.execute(text("SELECT 1"))
        revision = session.scalar(text("SELECT version_num FROM alembic_version"))
        return CheckResult(status="ok", summary=f"{kind} is connected", detail=f"Schema version {revision}")
    except Exception as exc:
        session.rollback()
        logger.warning("database_check_failed", extra={"error_type": type(exc).__name__})
        return CheckResult(
            status="unavailable", summary=f"{kind} did not answer", detail="Run ./doculens migrate, then restart."
        )


def check_worker(session: Session) -> CheckResult:
    settings = get_settings()
    cutoff = utcnow() - timedelta(seconds=max(15, settings.worker_heartbeat_seconds * 3))
    alive = (
        session.scalar(select(func.count()).select_from(WorkerHeartbeat).where(WorkerHeartbeat.last_seen_at >= cutoff))
        or 0
    )
    if alive:
        return CheckResult(
            status="ok",
            summary="Running" if alive == 1 else f"{alive} workers running",
            detail="Uploaded documents are processed as they arrive.",
        )
    return CheckResult(
        status="unavailable",
        summary="Not running",
        detail="Uploaded documents will wait in the queue. Start the worker with: ./doculens worker",
    )


def system_status(session: Session, storage: FileStorage, preferences: Preferences) -> SystemStatus:
    settings = get_settings()
    ocr = check_ocr()
    known = {language.tesseract for language in LANGUAGES.values()}
    packs = [
        LanguagePack(
            code=language.code,
            label=language.label,
            pack=language.tesseract,
            installed=language.tesseract in ocr.languages,
            enabled=language.code in preferences.ocr_languages,
        )
        for language in LANGUAGES.values()
    ]
    missing = [pack.label for pack in packs if pack.enabled and not pack.installed]
    if not ocr.available:
        ocr_result = CheckResult(status="unavailable", summary="Tesseract is not available", detail=ocr.message)
    elif missing:
        ocr_result = CheckResult(
            status="warning",
            summary=f"Tesseract {ocr.version}",
            detail=f"Missing language packs: {', '.join(missing)}. Run ./doculens ocr-setup.",
        )
    else:
        ocr_result = CheckResult(
            status="ok", summary=f"Tesseract {ocr.version}", detail="Scans and images can be read."
        )

    photo = check_photo_reader()
    if not photo.available:
        photo_result = CheckResult(status="off", summary="Not in use (optional)", detail=photo.message)
    elif not photo.arabic:
        photo_result = CheckResult(
            status="warning",
            summary=f"RapidOCR {photo.version}",
            detail="Its Arabic model is missing. Run ./doculens ocr-setup --photos.",
        )
    else:
        photo_result = CheckResult(
            status="ok", summary=f"RapidOCR {photo.version}", detail="Photos and scans are read with it first."
        )

    model = OllamaClient(settings.ollama_url).status()
    names = {item.name for item in model.models}
    if not preferences.local_model_enabled:
        local = CheckResult(
            status="off",
            summary="Turned off",
            detail=model.message or f"Ollama {model.version} is available on this computer.",
        )
    elif not model.running:
        local = CheckResult(
            status="warning",
            summary="Ollama is not running",
            detail=f"{model.message} The built-in rules are used meanwhile.",
        )
    elif preferences.local_model not in names:
        local = CheckResult(
            status="warning", summary="No model selected", detail="Choose an installed model in Processing settings."
        )
    else:
        local = CheckResult(status="ok", summary=f"Ollama {model.version}", detail=f"Using {preferences.local_model}")

    database_bytes = None
    path = settings.data_dir / "doculens.db"
    if settings.database_url is None and path.is_file():
        database_bytes = total_size(settings.data_dir.glob("doculens.db*"))
    return SystemStatus(
        version=__version__,
        api=CheckResult(status="ok", summary="Connected", detail=f"Version {__version__}"),
        database=check_database(session),
        worker=check_worker(session),
        ocr=ocr_result,
        photo_ocr=photo_result,
        local_model=local,
        languages=packs,
        other_language_packs=len([pack for pack in ocr.languages if pack not in known and pack not in {"osd", "equ"}]),
        local_models=[
            LocalModelInfo(name=m.name, size_bytes=m.size_bytes, parameters=m.parameters) for m in model.models
        ],
        selected_model=preferences.local_model,
        queue_length=session.scalar(
            select(func.count()).select_from(ProcessingJob).where(ProcessingJob.status == JobStatus.QUEUED)
        )
        or 0,
        storage=StorageUsage(
            **storage.usage(),
            database_bytes=database_bytes,
            documents=session.scalar(select(func.count()).select_from(Document)) or 0,
        ),
    )
