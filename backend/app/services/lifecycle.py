"""Deleting documents and applying the retention policy."""

import logging
from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import AuditLog, Document
from app.models.enums import AuditAction, DocumentStatus
from app.services.audit.log import SYSTEM_ACTOR, record
from app.services.ingestion.storage import FileStorage
from app.services.preferences import Preferences

logger = logging.getLogger("doculens.lifecycle")


def delete_documents(
    session: Session, storage: FileStorage, documents: Sequence[Document], *, actor: str, note: str | None = None
) -> int:
    """Remove rows first, then files, so a crash can leave an orphan file but never a broken record."""
    targets = [(document.id, document.stored_filename) for document in documents]
    for document in documents:
        entry = record(session, AuditAction.DELETED, actor=actor, document=document, note=note)
        entry.document_id = None
        session.delete(document)
    session.commit()
    for document_id, stored in targets:
        storage.delete_original(stored)
        storage.clear_derived(document_id)
    logger.info("documents_deleted", extra={"count": len(targets)})
    return len(targets)


def clear_workspace(session: Session, storage: FileStorage, *, actor: str) -> int:
    documents = session.scalars(select(Document)).all()
    count = len(documents)
    targets = [(document.id, document.stored_filename) for document in documents]
    for document in documents:
        session.delete(document)
    session.flush()
    # History names documents that no longer exist, so it goes too.
    session.query(AuditLog).delete()
    record(session, AuditAction.WORKSPACE_CLEARED, actor=actor, note=f"{count} documents deleted")
    session.commit()
    for document_id, stored in targets:
        storage.delete_original(stored)
        storage.clear_derived(document_id)
    return count


def apply_retention(session: Session, storage: FileStorage, preferences: Preferences) -> int:
    """Act on decided documents only. A document waiting for review is never removed."""
    if preferences.retention_days is None:
        return 0
    cutoff = utcnow() - timedelta(days=preferences.retention_days)
    due = session.scalars(
        select(Document).where(
            Document.processing_status.in_([DocumentStatus.APPROVED, DocumentStatus.REJECTED]),
            func.coalesce(Document.reviewed_at, Document.uploaded_at) < cutoff,
        )
    ).all()
    note = f"Older than {preferences.retention_days} days"
    if preferences.retention_scope == "documents":
        return delete_documents(session, storage, due, actor=SYSTEM_ACTOR, note=note) if due else 0
    purged = [document for document in due if document.source_purged_at is None]
    for document in purged:
        document.source_purged_at = utcnow()
        record(
            session,
            AuditAction.RETENTION_APPLIED,
            actor=SYSTEM_ACTOR,
            document=document,
            note=f"{note}: original file removed",
        )
    session.commit()
    for document in purged:
        storage.delete_original(document.stored_filename)
        storage.clear_derived(document.id)
    return len(purged)
