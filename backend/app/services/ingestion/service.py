"""Accept an upload: check it, store it, record it and queue it."""

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError
from app.core.security import clean_display_name
from app.models import Document
from app.models.enums import AuditAction, DocumentStatus, JobTrigger
from app.repositories.jobs import enqueue
from app.services.audit.log import record
from app.services.ingestion.storage import FileStorage
from app.services.ingestion.validation import inspect_file
from app.services.preferences import Preferences

logger = logging.getLogger("doculens.ingestion")
_ONE_AT_A_TIME = threading.Lock()


class DuplicateFileError(ConflictError):
    code = "duplicate"


@dataclass(frozen=True)
class UploadOptions:
    document_type: str | None = None
    language: str | None = None
    allow_duplicate: bool = False
    is_sample: bool = False


def ingest(
    session: Session,
    storage: FileStorage,
    preferences: Preferences,
    source: BinaryIO,
    filename: str | None,
    declared_type: str | None,
    options: UploadOptions,
) -> Document:
    """Commits on success. On any failure nothing is left on disk or in the database."""
    settings = get_settings()
    name = clean_display_name(filename)
    limit = min(preferences.max_upload_mb, settings.hard_max_upload_mb) * 1024 * 1024
    temporary, size, digest = storage.receive(source, max_bytes=limit)
    stored: str | None = None
    held = False
    try:
        facts = inspect_file(
            temporary, name, declared_type, max_pages=min(preferences.max_pages, settings.hard_max_pages)
        )
        # Looking for a twin and storing the new document belong together, or two copies sent at once both get in.
        held = _ONE_AT_A_TIME.acquire()
        if not options.allow_duplicate:
            twin = session.scalar(
                select(Document).where(Document.sha256 == digest).order_by(Document.uploaded_at.desc()).limit(1)
            )
            if twin is not None:
                raise DuplicateFileError(
                    f"This file is already in the workspace as “{twin.original_filename}”.",
                    details={"document_id": twin.id, "filename": twin.original_filename},
                )
        stored = storage.keep(temporary, facts.kind.extension)
        requested_type = options.document_type or _none_if_auto(preferences.default_document_type)
        document = Document(
            original_filename=name,
            stored_filename=stored,
            mime_type=facts.kind.mime,
            file_size=size,
            sha256=digest,
            page_count=facts.page_count,
            requested_type=requested_type,
            requested_language=options.language or _none_if_auto(preferences.default_language),
            processing_status=DocumentStatus.UPLOADED,
            is_sample=options.is_sample,
        )
        session.add(document)
        session.flush()
        record(
            session, AuditAction.UPLOADED, actor=preferences.actor, document=document, new=DocumentStatus.UPLOADED.value
        )
        enqueue(session, document, JobTrigger.UPLOAD)
        session.commit()
    except BaseException:
        session.rollback()
        temporary.unlink(missing_ok=True)
        if stored:
            storage.delete_original(stored)
        raise
    finally:
        if held:
            _ONE_AT_A_TIME.release()
    logger.info("document_accepted", extra={"document_id": document.id, "bytes": size, "pages": facts.page_count})
    return document


def _none_if_auto(value: str) -> str | None:
    return None if value == "auto" else value


def sample_files(directory: Path) -> list[Path]:
    suffixes = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}
    return sorted(p for p in directory.glob("*") if p.suffix.lower() in suffixes) if directory.is_dir() else []


def load_samples(session: Session, storage: FileStorage, preferences: Preferences) -> tuple[list[Document], int]:
    """Send the fictional samples through the same door as any upload. Returns (added, already there)."""
    added, present = [], 0
    for path in sample_files(get_settings().samples_dir):
        try:
            with path.open("rb") as handle:
                # Preferences such as a default type must not mislabel the varied samples.
                neutral = preferences.model_copy(update={"default_document_type": "auto", "default_language": "auto"})
                added.append(ingest(session, storage, neutral, handle, path.name, None, UploadOptions(is_sample=True)))
        except DuplicateFileError:
            present += 1
    return added, present
