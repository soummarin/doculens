from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import AuditEntry
from app.schemas.documents import DocumentSummary


class StatusCount(BaseModel):
    status: str
    count: int


class TypeCount(BaseModel):
    type: str
    label: str
    count: int


class DayCount(BaseModel):
    start: date
    end: date
    processed: int
    failed: int


class Totals(BaseModel):
    documents: int
    processed: int
    in_progress: int
    needs_review: int
    approved: int
    rejected: int
    failed: int


class DashboardResponse(BaseModel):
    workspace_name: str
    totals: Totals
    trend: list[DayCount]
    types: list[TypeCount]
    recent: list[DocumentSummary]
    activity: list[AuditEntry]
    oldest_waiting: DocumentSummary | None


class FieldCorrections(BaseModel):
    document_type: str
    field_name: str
    field_label: str
    corrections: int
    extracted: int


class Timing(BaseModel):
    """How long completed runs took. "scanned" runs needed OCR for at least one page."""

    kind: Literal["digital", "scanned"]
    runs: int
    median_ms: float
    average_ms: float
    slowest_ms: float


class AnalyticsResponse(BaseModel):
    from_date: date
    to_date: date
    bucket: str
    documents_uploaded: int
    attempts_finished: int
    processed: int
    documents_processed: int
    failed: int
    failure_rate: float | None
    average_duration_ms: float | None
    median_duration_ms: float | None
    timings: list[Timing]
    decisions: int
    approved: int
    rejected: int
    approval_rate: float | None
    backlog: int
    oldest_waiting_since: datetime | None
    corrected_fields: int
    series: list[DayCount]
    types: list[TypeCount]
    corrections: list[FieldCorrections]
