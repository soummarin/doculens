from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import DocumentType
from app.schemas.common import AuditEntry
from app.schemas.documents import Attempt, DocumentSummary, PageInfo


class EvidenceBox(BaseModel):
    """A highlight, as fractions of the page width and height."""

    page: int
    x: float
    y: float
    w: float
    h: float
    role: str


class ConfidenceFactor(BaseModel):
    code: str
    label: str
    effect: float


class ReviewField(BaseModel):
    name: str
    label: str
    type: str
    group: str
    required: bool
    hint: str | None
    value: Any | None
    original_value: Any | None
    confidence: float | None
    confidence_factors: list[ConfidenceFactor]
    method: str | None
    page: int | None
    evidence_text: str | None
    boxes: list[EvidenceBox]
    is_corrected: bool
    corrected_by: str | None
    corrected_at: datetime | None


class IssueOut(BaseModel):
    code: str
    severity: str
    message: str
    field: str | None


class Signal(BaseModel):
    label: str
    points: float | None = None


class Classification(BaseModel):
    type: DocumentType | None
    method: str | None
    confidence: float | None
    signals: list[Signal]


class ProcessingWarning(BaseModel):
    code: str
    message: str


class Decision(BaseModel):
    status: str
    reviewer: str | None
    comments: str | None
    updated_at: datetime


class ReviewWorkspace(BaseModel):
    document: DocumentSummary
    classification: Classification
    language: str | None
    requested_language: str | None
    engine: str | None
    can_edit: bool
    file_available: bool
    pages: list[PageInfo]
    fields: list[ReviewField]
    issues: list[IssueOut]
    warnings: list[ProcessingWarning]
    decision: Decision | None
    attempts: list[Attempt]
    # Changes when the document is processed again, so page images are not served from cache.
    version: int


class FieldChange(BaseModel):
    name: str = Field(max_length=64)
    value: Any | None = None


class FieldChanges(BaseModel):
    changes: list[FieldChange] = Field(min_length=1, max_length=60)


class ApproveRequest(BaseModel):
    comments: str | None = Field(None, max_length=2000)
    acknowledge_issues: bool = Field(False, description="Required when errors such as missing fields remain.")


class RejectRequest(BaseModel):
    comments: str = Field(min_length=1, max_length=2000)


class History(BaseModel):
    items: list[AuditEntry]


class QueueNeighbours(BaseModel):
    waiting: int
    next_id: str | None
