"""Queries that list, search and summarise documents."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Select, String, cast, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import NotFoundError
from app.models import Document, ExtractedField, ExtractionResult, ProcessingJob
from app.schemas.documents import DocumentSummary, JobProgress
from app.services.extraction.schema import schema_for


@dataclass(frozen=True)
class DocumentFilter:
    query: str | None = None
    types: Sequence[str] = ()
    statuses: Sequence[str] = ()
    processed_from: datetime | None = None
    processed_to: datetime | None = None
    ids: Sequence[str] = ()


def latest_result_ids() -> Select[tuple[int]]:
    return select(func.max(ExtractionResult.id)).group_by(ExtractionResult.document_id)


SORTS = {
    "uploaded": Document.uploaded_at,
    "processed": Document.processed_at,
    "name": func.lower(Document.original_filename),
    "type": Document.document_type,
    "status": Document.processing_status,
    "size": Document.file_size,
}


def get_document(session: Session, document_id: str) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise NotFoundError("This document does not exist. It may have been deleted.")
    return document


def current_result(session: Session, document_id: str) -> ExtractionResult | None:
    return session.scalar(
        select(ExtractionResult)
        .where(ExtractionResult.document_id == document_id)
        .order_by(ExtractionResult.id.desc())
        .limit(1)
    )


def apply_filter(statement: Select[Any], criteria: DocumentFilter) -> Select[Any]:
    if criteria.ids:
        statement = statement.where(Document.id.in_(criteria.ids))
    if criteria.types:
        statement = statement.where(Document.document_type.in_(criteria.types))
    if criteria.statuses:
        statement = statement.where(Document.processing_status.in_(criteria.statuses))
    if criteria.processed_from:
        statement = statement.where(Document.processed_at >= criteria.processed_from)
    if criteria.processed_to:
        statement = statement.where(Document.processed_at < criteria.processed_to)
    for word in (criteria.query or "").split()[:8]:
        # Every word must appear somewhere: the name, the source text or a value. Values hold plain numbers, so
        # 1571.36 finds a document that prints 1,571.36.
        in_text = select(ExtractionResult.document_id).where(
            ExtractionResult.id.in_(latest_result_ids()),
            ExtractionResult.raw_extracted_text.icontains(word, autoescape=True),
        )
        in_fields = (
            select(ExtractionResult.document_id)
            .join(ExtractedField)
            .where(
                ExtractionResult.id.in_(latest_result_ids()),
                cast(ExtractedField.field_value, String).icontains(word, autoescape=True),
            )
        )
        statement = statement.where(
            or_(
                Document.original_filename.icontains(word, autoescape=True),
                Document.id.in_(in_text),
                Document.id.in_(in_fields),
            )
        )
    return statement


def list_documents(
    session: Session, criteria: DocumentFilter, *, sort: str, descending: bool, page: int, page_size: int
) -> tuple[list[Document], int]:
    total = session.scalar(apply_filter(select(func.count(Document.id)), criteria)) or 0
    column = SORTS[sort]
    ordering = column.desc().nulls_last() if descending else column.asc().nulls_last()
    statement = (
        apply_filter(select(Document), criteria)
        .order_by(ordering, Document.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(session.scalars(statement)), total


def summarise(session: Session, documents: Sequence[Document], query: str | None = None) -> list[DocumentSummary]:
    """Build list rows with two extra queries, however many documents there are."""
    ids = [document.id for document in documents]
    if not ids:
        return []
    results = {
        result.document_id: result
        for result in session.scalars(
            select(ExtractionResult).where(
                ExtractionResult.document_id.in_(ids), ExtractionResult.id.in_(latest_result_ids())
            )
        )
    }
    newest = (
        select(func.max(ProcessingJob.id)).where(ProcessingJob.document_id.in_(ids)).group_by(ProcessingJob.document_id)
    )
    jobs = {job.document_id: job for job in session.scalars(select(ProcessingJob).where(ProcessingJob.id.in_(newest)))}
    return [_summary(document, results.get(document.id), jobs.get(document.id), query) for document in documents]


def _summary(
    document: Document, result: ExtractionResult | None, job: ProcessingJob | None, query: str | None
) -> DocumentSummary:
    summary = DocumentSummary(
        id=document.id,
        filename=document.original_filename,
        mime_type=document.mime_type,
        file_size=document.file_size,
        page_count=document.page_count,
        document_type=document.document_type,
        status=document.processing_status,
        error_message=document.error_message,
        is_sample=document.is_sample,
        uploaded_at=document.uploaded_at,
        processed_at=document.processed_at,
        approved_at=document.approved_at,
        job=JobProgress.model_validate(job) if job else None,
    )
    if result is not None:
        schema, data = schema_for(result.document_type), result.structured_data
        party = data.get(schema.party_field) if schema.party_field else None
        summary.party = ", ".join(party) if isinstance(party, list) else party
        reference = data.get(schema.reference_field) if schema.reference_field else None
        summary.reference = reference
        amount = data.get(schema.amount_field) if schema.amount_field else None
        summary.amount = float(amount) if isinstance(amount, int | float) else None
        summary.currency = data.get("currency") if summary.amount is not None else None
        summary.overall_confidence = result.overall_confidence
        summary.error_count, summary.warning_count = result.error_count, result.warning_count
        if query:
            summary.match = _snippet(result.raw_extracted_text, query)
    return summary


def _snippet(text: str, query: str, around: int = 48) -> str | None:
    for word in query.split():
        match = re.search(re.escape(word), text, re.IGNORECASE)
        if match:
            left, right = max(0, match.start() - around), min(len(text), match.end() + around)
            piece = " ".join(text[left:right].split())
            return f"{'… ' if left else ''}{piece}{' …' if right < len(text) else ''}"
    return None


def load_for_review(session: Session, document_id: str) -> tuple[Document, ExtractionResult | None]:
    document = session.scalar(select(Document).where(Document.id == document_id).options(joinedload(Document.pages)))
    if document is None:
        raise NotFoundError("This document does not exist. It may have been deleted.")
    return document, current_result(session, document_id)
