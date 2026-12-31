"""Append-only audit trail."""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog, Document
from app.models.enums import AuditAction, DocumentStatus

SYSTEM_ACTOR = "DocuLens"


def record(
    session: Session,
    action: AuditAction,
    *,
    actor: str,
    document: Document | None = None,
    document_name: str | None = None,
    field: str | None = None,
    previous: Any = None,
    new: Any = None,
    note: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        document_id=document.id if document else None,
        document_name=document.original_filename if document else document_name,
        action=action,
        field_name=field,
        previous_value=previous,
        new_value=new,
        note=note,
        performed_by=actor,
    )
    session.add(entry)
    return entry


def set_status(session: Session, document: Document, status: DocumentStatus, *, actor: str = SYSTEM_ACTOR) -> None:
    """The only way a document changes status, so no transition goes unrecorded."""
    previous = document.processing_status
    if previous == status:
        return
    document.processing_status = status
    record(session, AuditAction.STATUS_CHANGED, actor=actor, document=document, previous=previous, new=status.value)
