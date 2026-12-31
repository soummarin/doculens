"""Collect documents for export and log what left the workspace."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import utcnow
from app.core.errors import ConflictError, NotFoundError
from app.models import Document, ExtractionResult
from app.models.enums import AuditAction, DocumentStatus, ReviewStatus
from app.repositories.documents import latest_result_ids
from app.services.audit.log import record
from app.services.export.writers import ExportDocument, ExportField, to_csv, to_json, to_xlsx
from app.services.extraction.schema import schema_for

MEDIA = {
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@dataclass(frozen=True)
class ExportFile:
    filename: str
    media_type: str
    content: bytes


def collect(session: Session, ids: Sequence[str], *, approved_only: bool) -> list[tuple[Document, ExportDocument]]:
    documents = {
        document.id: document
        for document in session.scalars(
            select(Document).where(Document.id.in_(ids)).options(selectinload(Document.reviews))
        )
    }
    missing = [document_id for document_id in ids if document_id not in documents]
    if missing:
        raise NotFoundError("Some of the selected documents no longer exist. Refresh the list and try again.")
    if approved_only:
        waiting = [d.original_filename for d in documents.values() if d.processing_status != DocumentStatus.APPROVED]
        if waiting:
            raise ConflictError(
                "Only approved documents can be exported together. Approve or deselect the others.",
                code="not_approved",
                details=waiting[:20],
            )
    results = {
        result.document_id: result
        for result in session.scalars(
            select(ExtractionResult)
            .where(ExtractionResult.document_id.in_(ids), ExtractionResult.id.in_(latest_result_ids()))
            .options(selectinload(ExtractionResult.fields))
        )
    }
    collected = []
    for document_id in dict.fromkeys(ids):
        document, result = documents[document_id], results.get(document_id)
        if result is None:
            raise ConflictError("This document has no extracted information to export yet.", code="nothing_to_export")
        collected.append((document, _export_document(document, result)))
    return collected


def _export_document(document: Document, result: ExtractionResult) -> ExportDocument:
    schema = schema_for(result.document_type)
    decision = next(
        (r for r in reversed(document.reviews) if r.review_status in {ReviewStatus.APPROVED, ReviewStatus.REJECTED}),
        None,
    )
    fields = []
    for item in result.fields:
        spec = schema.field(item.field_name)
        if spec:
            fields.append(
                ExportField(
                    name=spec.name,
                    label=spec.label,
                    type=spec.type,
                    value=item.field_value,
                    original_value=item.original_value,
                    confidence=item.confidence,
                    method=item.extraction_method,
                    page=item.page_number,
                    evidence=item.evidence_text,
                    corrected=item.is_corrected,
                    corrected_by=item.corrected_by,
                )
            )
    return ExportDocument(
        id=document.id,
        filename=document.original_filename,
        type=result.document_type,
        type_label=schema.label,
        status=document.processing_status,
        uploaded_at=document.uploaded_at,
        approved_at=document.approved_at,
        reviewer=decision.reviewer if decision and document.reviewed_at else None,
        engine=result.extraction_engine,
        fields=fields,
    )


def export(
    session: Session,
    ids: Sequence[str],
    file_format: str,
    *,
    actor: str,
    layout: str = "documents",
    approved_only: bool = True,
) -> ExportFile:
    collected = collect(session, ids, approved_only=approved_only)
    documents = [item for _, item in collected]
    if (
        layout == "line_items"
        and file_format == "csv"
        and not any(document.value("line_items") for document in documents)
    ):
        raise ConflictError("None of the selected documents has line items.", code="nothing_to_export")
    now = utcnow()
    content = {
        "csv": lambda: to_csv(documents, layout),
        "json": lambda: to_json(documents, now),
        "xlsx": lambda: to_xlsx(documents),
    }[file_format]()
    for document, _ in collected:
        record(session, AuditAction.EXPORTED, actor=actor, document=document, new=file_format.upper())
    session.commit()
    return ExportFile(_filename(documents, file_format, layout, now), MEDIA[file_format], content)


def _filename(documents: Sequence[ExportDocument], file_format: str, layout: str, now: datetime) -> str:
    if len(documents) == 1:
        stem = documents[0].filename.rsplit(".", 1)[0]
        draft = "" if documents[0].status == DocumentStatus.APPROVED else "-draft"
        return f"{stem}{draft}.{file_format}"
    suffix = "-line-items" if layout == "line_items" and file_format == "csv" else ""
    return f"doculens-export-{now:%Y%m%d-%H%M%S}{suffix}.{file_format}"
