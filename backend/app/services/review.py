"""Review: corrections, decisions and the workspace view that ties a document together."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.core.errors import AppError, ConflictError
from app.models import AuditLog, Document, ExtractedField, ExtractionResult, Review
from app.models.enums import REVIEWABLE_STATUSES, AuditAction, DocumentStatus, ReviewStatus
from app.repositories.documents import get_document, load_for_review, summarise
from app.schemas.common import AuditEntry
from app.schemas.documents import Attempt, PageInfo
from app.schemas.review import (
    Classification,
    Decision,
    FieldChange,
    IssueOut,
    QueueNeighbours,
    ReviewField,
    ReviewWorkspace,
)
from app.services.audit.log import record, set_status
from app.services.extraction.schema import FieldType, schema_for
from app.services.ingestion.storage import FileStorage
from app.services.preferences import Preferences
from app.services.validation.rules import Issue, normalize_value, validate

OPEN = (ReviewStatus.PENDING, ReviewStatus.IN_PROGRESS)


class FieldErrors(AppError):
    status_code = 422
    code = "invalid_fields"


def build_workspace(session: Session, storage: FileStorage, document_id: str) -> ReviewWorkspace:
    document, result = load_for_review(session, document_id)
    decisions = [review for review in document.reviews if review.review_status != ReviewStatus.SUPERSEDED]
    latest = decisions[-1] if decisions else None
    return ReviewWorkspace(
        document=summarise(session, [document])[0],
        classification=Classification(
            type=document.document_type,
            method=document.classification_method,
            confidence=document.classification_confidence,
            signals=document.classification_signals or [],
        ),
        language=document.detected_language,
        requested_language=document.requested_language,
        engine=result.extraction_engine if result else None,
        can_edit=document.processing_status == DocumentStatus.NEEDS_REVIEW and result is not None,
        file_available=document.source_purged_at is None and storage.path(document.stored_filename).is_file(),
        pages=[
            PageInfo(
                page_number=page.page_number,
                width=page.width,
                height=page.height,
                method=page.method,
                word_count=page.word_count,
                ocr_confidence=page.ocr_confidence,
                straightened=page.corrected_image,
            )
            for page in document.pages
        ],
        fields=_fields(result),
        issues=[IssueOut(**issue.as_dict()) for issue in _issues(result)],
        warnings=result.warnings if result else [],
        decision=Decision(
            status=latest.review_status,
            reviewer=latest.reviewer,
            comments=latest.comments,
            updated_at=latest.updated_at,
        )
        if latest
        else None,
        attempts=[Attempt.model_validate(job) for job in reversed(document.jobs)],
        version=result.id if result else 0,
    )


def _fields(result: ExtractionResult | None) -> list[ReviewField]:
    if result is None:
        return []
    schema = schema_for(result.document_type)
    fields = []
    for stored in result.fields:
        spec = schema.field(stored.field_name)
        if spec is None:  # The schema moved on since this result was made.
            continue
        fields.append(
            ReviewField(
                name=spec.name,
                label=spec.label,
                type=spec.type,
                group=spec.group,
                required=spec.required,
                hint=spec.hint,
                value=stored.field_value,
                original_value=stored.original_value,
                confidence=stored.confidence,
                confidence_factors=stored.confidence_factors or [],
                method=stored.extraction_method,
                page=stored.page_number,
                evidence_text=stored.evidence_text,
                boxes=stored.evidence_coordinates or [],
                is_corrected=stored.is_corrected,
                corrected_by=stored.corrected_by,
                corrected_at=stored.corrected_at,
            )
        )
    return fields


def _issues(result: ExtractionResult | None) -> list[Issue]:
    return validate(result.document_type, result.structured_data) if result else []


def _reviewable(
    session: Session, document_id: str, *, allowed: Sequence[DocumentStatus]
) -> tuple[Document, ExtractionResult]:
    document, result = load_for_review(session, document_id)
    if document.processing_status not in REVIEWABLE_STATUSES or result is None:
        raise ConflictError("This document is not ready for review yet.", code="not_reviewable")
    if document.processing_status not in allowed:
        raise ConflictError(
            f"This document is already {document.processing_status}. Reopen it to make changes.", code="already_decided"
        )
    return document, result


def _open_review(document: Document, session: Session) -> Review:
    current = next((review for review in reversed(document.reviews) if review.review_status in OPEN), None)
    if current is None:
        current = Review(document_id=document.id)
        document.reviews.append(current)
        session.flush()
    return current


def save_corrections(
    session: Session, document_id: str, changes: Sequence[FieldChange], preferences: Preferences
) -> int:
    """Apply edits together or not at all. Returns how many values really changed."""
    document, result = _reviewable(session, document_id, allowed=[DocumentStatus.NEEDS_REVIEW])
    schema = schema_for(result.document_type)
    stored: dict[str, ExtractedField] = {item.field_name: item for item in result.fields}
    problems, accepted = {}, {}
    for change in changes:
        spec = schema.field(change.name)
        if spec is None or change.name not in stored:
            problems[change.name] = "This field does not belong to this document type."
            continue
        try:
            accepted[change.name] = normalize_value(spec, change.value, day_first=preferences.day_first)
        except ValueError as exc:
            problems[change.name] = str(exc)
    if problems:
        raise FieldErrors(next(iter(problems.values())), details=problems)

    now = utcnow()
    changed = 0
    data = dict(result.structured_data)
    for name, value in accepted.items():
        item = stored[name]
        if item.field_value == value:
            continue
        record(
            session,
            AuditAction.FIELD_CORRECTED,
            actor=preferences.actor,
            document=document,
            field=name,
            previous=item.field_value,
            new=value,
        )
        item.field_value = data[name] = value
        # Typing the engine's value back in undoes the correction.
        item.is_corrected = value != item.original_value
        item.corrected_by = preferences.actor if item.is_corrected else None
        item.corrected_at = now if item.is_corrected else None
        changed += 1
    if changed:
        result.structured_data = data
        issues = validate(result.document_type, data)
        result.error_count = sum(issue.severity == "error" for issue in issues)
        result.warning_count = sum(issue.severity == "warning" for issue in issues)
        review = _open_review(document, session)
        review.review_status = ReviewStatus.IN_PROGRESS
        review.reviewer = preferences.actor
        review.updated_at = now
    session.commit()
    return changed


def approve(
    session: Session, document_id: str, preferences: Preferences, comments: str | None, acknowledged: bool
) -> None:
    document, result = _reviewable(session, document_id, allowed=[DocumentStatus.NEEDS_REVIEW])
    errors = [issue for issue in _issues(result) if issue.severity == "error"]
    if errors and not acknowledged:
        raise ConflictError(
            "Some required information is missing or invalid.",
            code="unresolved_issues",
            details=[issue.as_dict() for issue in errors],
        )
    note = comments.strip() if comments and comments.strip() else None
    if errors:
        unresolved = "Approved with open issues: " + " ".join(issue.message for issue in errors)
        note = f"{note}\n{unresolved}" if note else unresolved
    _decide(session, document, preferences, ReviewStatus.APPROVED, DocumentStatus.APPROVED, AuditAction.APPROVED, note)


def reject(session: Session, document_id: str, preferences: Preferences, comments: str) -> None:
    document, _ = _reviewable(session, document_id, allowed=[DocumentStatus.NEEDS_REVIEW])
    _decide(
        session,
        document,
        preferences,
        ReviewStatus.REJECTED,
        DocumentStatus.REJECTED,
        AuditAction.REJECTED,
        comments.strip(),
    )


def _decide(
    session: Session,
    document: Document,
    preferences: Preferences,
    review_status: ReviewStatus,
    status: DocumentStatus,
    action: AuditAction,
    note: str | None,
) -> None:
    now = utcnow()
    review = _open_review(document, session)
    review.review_status, review.reviewer, review.comments, review.updated_at = (
        review_status,
        preferences.actor,
        note,
        now,
    )
    document.reviewed_at = now
    document.approved_at = now if status is DocumentStatus.APPROVED else None
    record(session, action, actor=preferences.actor, document=document, note=note)
    set_status(session, document, status, actor=preferences.actor)
    session.commit()


def reopen(session: Session, document_id: str, preferences: Preferences) -> None:
    document, _ = _reviewable(session, document_id, allowed=[DocumentStatus.APPROVED, DocumentStatus.REJECTED])
    document.reviewed_at = document.approved_at = None
    session.add(Review(document_id=document.id, reviewer=preferences.actor, review_status=ReviewStatus.PENDING))
    record(session, AuditAction.REOPENED, actor=preferences.actor, document=document)
    set_status(session, document, DocumentStatus.NEEDS_REVIEW, actor=preferences.actor)
    session.commit()


def neighbours(session: Session, document_id: str) -> QueueNeighbours:
    """The next document to review after this one, oldest first, wrapping round."""
    waiting = select(Document.id).where(
        Document.processing_status == DocumentStatus.NEEDS_REVIEW, Document.id != document_id
    )
    ordered = waiting.order_by(Document.uploaded_at, Document.id)
    current = get_document(session, document_id)
    following = session.scalar(ordered.where(Document.uploaded_at >= current.uploaded_at).limit(1))
    count = session.scalar(select(func.count()).select_from(waiting.subquery())) or 0
    return QueueNeighbours(waiting=count, next_id=following or session.scalar(ordered.limit(1)))


def audit_entries(session: Session, entries: Sequence[AuditLog]) -> list[AuditEntry]:
    """Attach readable field labels, so the interface does not need the schema of each document."""
    ids = {entry.document_id for entry in entries if entry.field_name and entry.document_id}
    types = (
        dict(session.execute(select(Document.id, Document.document_type).where(Document.id.in_(ids))).all())
        if ids
        else {}
    )
    output = []
    for entry in entries:
        item = AuditEntry.model_validate(entry)
        document_type = types.get(entry.document_id)
        spec = schema_for(document_type).field(entry.field_name) if document_type and entry.field_name else None
        if entry.field_name:
            item.field_label = spec.label if spec else entry.field_name.replace("_", " ").capitalize()
        if spec and spec.type in {FieldType.LINE_ITEMS, FieldType.CLAUSES, FieldType.DATED_NOTES}:
            # Rows are too long for a timeline. Their full history stays in the database.
            item.previous_value = _count(entry.previous_value)
            item.new_value = _count(entry.new_value)
        output.append(item)
    return output


def _count(value: object) -> str | None:
    if not isinstance(value, list):
        return None
    return f"{len(value)} {'row' if len(value) == 1 else 'rows'}"
