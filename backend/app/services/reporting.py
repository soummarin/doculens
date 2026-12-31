"""Dashboard and analytics figures. Every number is counted from stored rows."""

import re
import statistics
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import AuditLog, Document, ExtractedField, ExtractionResult, ProcessingJob, Review
from app.models.enums import (
    IN_PROGRESS_STATUSES,
    AuditAction,
    DocumentStatus,
    DocumentType,
    JobStatus,
    ReviewStatus,
)
from app.repositories.documents import summarise
from app.schemas.reporting import (
    AnalyticsResponse,
    DashboardResponse,
    DayCount,
    FieldCorrections,
    Timing,
    Totals,
    TypeCount,
)
from app.services.extraction.schema import SCHEMAS, schema_for
from app.services.preferences import load_preferences
from app.services.review import audit_entries

S = DocumentStatus
TREND_DAYS = 14
# Internal steps are recorded for auditing but would drown the timeline.
_TIMELINE = [
    AuditAction.UPLOADED,
    AuditAction.PROCESSED,
    AuditAction.PROCESSING_FAILED,
    AuditAction.REPROCESS_REQUESTED,
    AuditAction.FIELD_CORRECTED,
    AuditAction.APPROVED,
    AuditAction.REJECTED,
    AuditAction.REOPENED,
    AuditAction.EXPORTED,
    AuditAction.DELETED,
    AuditAction.RETENTION_APPLIED,
    AuditAction.WORKSPACE_CLEARED,
]


def day_start(day: date, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, zone).astimezone(UTC)


def _type_counts(counts: Iterable[tuple[str | None, int]]) -> list[TypeCount]:
    rows = [
        TypeCount(type=kind, label=SCHEMAS[DocumentType(kind)].plural, count=count)
        for kind, count in counts
        if kind is not None
    ]
    return sorted(rows, key=lambda row: (-row.count, row.label))


def _buckets(first: date, last: date) -> tuple[str, list[tuple[date, date]]]:
    """Days for short ranges, weeks for a quarter or two, months beyond that."""
    span = (last - first).days + 1
    if span <= 31:
        return "day", [(first + timedelta(days=i), first + timedelta(days=i)) for i in range(span)]
    if span <= 190:
        buckets, start = [], first
        while start <= last:
            end = min(start + timedelta(days=6 - start.weekday()), last)
            buckets.append((start, end))
            start = end + timedelta(days=1)
        return "week", buckets
    buckets, start = [], first
    while start <= last:
        following = (start.replace(day=1) + timedelta(days=32)).replace(day=1)
        end = min(following - timedelta(days=1), last)
        buckets.append((start, end))
        start = following
    return "month", buckets


def _series(session: Session, first: date, last: date, zone: ZoneInfo) -> tuple[str, list[DayCount], Sequence[Row]]:
    rows = session.execute(
        select(
            ProcessingJob.completed_at,
            ProcessingJob.status,
            ProcessingJob.duration_ms,
            ProcessingJob.engine,
            ProcessingJob.document_id,
        ).where(
            ProcessingJob.status.in_([JobStatus.COMPLETED, JobStatus.FAILED]),
            ProcessingJob.completed_at >= day_start(first, zone),
            ProcessingJob.completed_at < day_start(last + timedelta(days=1), zone),
        )
    ).all()
    per_day: Counter[tuple[date, str]] = Counter((row.completed_at.astimezone(zone).date(), row.status) for row in rows)
    name, buckets = _buckets(first, last)
    series = []
    for start, end in buckets:
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        series.append(
            DayCount(
                start=start,
                end=end,
                processed=sum(per_day[(day, JobStatus.COMPLETED)] for day in days),
                failed=sum(per_day[(day, JobStatus.FAILED)] for day in days),
            )
        )
    return name, series, rows


def dashboard(session: Session, zone: ZoneInfo) -> DashboardResponse:
    preferences = load_preferences(session)
    counts = dict(
        session.execute(select(Document.processing_status, func.count()).group_by(Document.processing_status)).all()
    )
    totals = Totals(
        documents=sum(counts.values()),
        processed=sum(counts.get(s, 0) for s in (S.NEEDS_REVIEW, S.APPROVED, S.REJECTED)),
        in_progress=sum(counts.get(s, 0) for s in IN_PROGRESS_STATUSES),
        needs_review=counts.get(S.NEEDS_REVIEW, 0),
        approved=counts.get(S.APPROVED, 0),
        rejected=counts.get(S.REJECTED, 0),
        failed=counts.get(S.FAILED, 0),
    )
    today = utcnow().astimezone(zone).date()
    _, trend, _ = _series(session, today - timedelta(days=TREND_DAYS - 1), today, zone)
    types = session.execute(select(Document.document_type, func.count()).group_by(Document.document_type)).all()
    recent = session.scalars(select(Document).order_by(Document.uploaded_at.desc(), Document.id).limit(7)).all()
    oldest = session.scalar(
        select(Document)
        .where(Document.processing_status == S.NEEDS_REVIEW)
        .order_by(Document.uploaded_at, Document.id)
        .limit(1)
    )
    entries = session.scalars(
        select(AuditLog)
        .where(AuditLog.action.in_(_TIMELINE))
        .order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
        .limit(9)
    ).all()
    return DashboardResponse(
        workspace_name=preferences.workspace_name,
        totals=totals,
        trend=trend,
        types=_type_counts(types),
        recent=summarise(session, recent),
        activity=audit_entries(session, entries),
        oldest_waiting=summarise(session, [oldest])[0] if oldest else None,
    )


def analytics(session: Session, first: date, last: date, zone: ZoneInfo) -> AnalyticsResponse:
    since, until = day_start(first, zone), day_start(last + timedelta(days=1), zone)
    bucket, series, finished = _series(session, first, last, zone)
    completed = [row for row in finished if row.status == JobStatus.COMPLETED]
    failed = len(finished) - len(completed)
    durations = [row.duration_ms for row in completed if row.duration_ms is not None]

    decisions = dict(
        session.execute(
            select(Review.review_status, func.count())
            .where(
                Review.review_status.in_([ReviewStatus.APPROVED, ReviewStatus.REJECTED]),
                Review.updated_at >= since,
                Review.updated_at < until,
            )
            .group_by(Review.review_status)
        ).all()
    )
    approved, rejected = decisions.get(ReviewStatus.APPROVED, 0), decisions.get(ReviewStatus.REJECTED, 0)
    decided = approved + rejected
    types = session.execute(
        select(Document.document_type, func.count())
        .where(Document.uploaded_at >= since, Document.uploaded_at < until)
        .group_by(Document.document_type)
    ).all()
    backlog, oldest = session.execute(
        select(func.count(), func.min(Document.uploaded_at)).where(Document.processing_status == S.NEEDS_REVIEW)
    ).one()
    corrections = _corrections(session, since, until)
    return AnalyticsResponse(
        from_date=first,
        to_date=last,
        bucket=bucket,
        documents_uploaded=session.scalar(
            select(func.count())
            .select_from(Document)
            .where(Document.uploaded_at >= since, Document.uploaded_at < until)
        )
        or 0,
        attempts_finished=len(finished),
        processed=len(completed),
        documents_processed=len({row.document_id for row in completed}),
        failed=failed,
        failure_rate=failed / len(finished) if finished else None,
        average_duration_ms=statistics.fmean(durations) if durations else None,
        median_duration_ms=statistics.median(durations) if durations else None,
        timings=_timings(completed),
        decisions=decided,
        approved=approved,
        rejected=rejected,
        approval_rate=approved / decided if decided else None,
        backlog=backlog,
        oldest_waiting_since=oldest,
        corrected_fields=sum(row.corrections for row in corrections),
        series=series,
        types=_type_counts(types),
        corrections=corrections[:10],
    )


def _timings(completed: Iterable[Row]) -> list[Timing]:
    """OCR takes many times longer than reading a digital PDF, so one figure for both would describe neither."""
    groups: dict[str, list[int]] = {"digital": [], "scanned": []}
    for row in completed:
        if row.duration_ms is not None:
            groups["scanned" if re.search(r"tesseract|rapidocr", row.engine or "") else "digital"].append(
                row.duration_ms
            )
    return [
        Timing(
            kind=kind,
            runs=len(values),
            median_ms=statistics.median(values),
            average_ms=statistics.fmean(values),
            slowest_ms=max(values),
        )
        for kind, values in groups.items()
        if values
    ]


def _corrections(session: Session, since: datetime, until: datetime) -> list[FieldCorrections]:
    """Fields whose current value differs from what was extracted, for documents processed in the range."""
    in_range = (ExtractionResult.created_at >= since, ExtractionResult.created_at < until)
    grouped = (ExtractionResult.document_type, ExtractedField.field_name)
    corrected = session.execute(
        select(*grouped, func.count())
        .join(ExtractionResult, ExtractedField.extraction_result_id == ExtractionResult.id)
        .where(ExtractedField.is_corrected.is_(True), *in_range)
        .group_by(*grouped)
    ).all()
    seen = {
        (kind, name): count
        for kind, name, count in session.execute(
            select(*grouped, func.count())
            .join(ExtractionResult, ExtractedField.extraction_result_id == ExtractionResult.id)
            .where(*in_range)
            .group_by(*grouped)
        )
    }
    rows = []
    for kind, name, count in corrected:
        spec = schema_for(kind).field(name)
        rows.append(
            FieldCorrections(
                document_type=kind,
                field_name=name,
                field_label=spec.label if spec else name,
                corrections=count,
                extracted=seen[(kind, name)],
            )
        )
    return sorted(rows, key=lambda row: (-row.corrections, row.field_label))
