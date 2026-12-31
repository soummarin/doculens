from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import DocumentStatus, DocumentType
from app.schemas.common import ApiModel


class JobProgress(ApiModel):
    attempt_number: int
    status: str
    stage: str
    pages_done: int
    pages_total: int | None


class DocumentSummary(BaseModel):
    """One row in a list."""

    id: str
    filename: str
    mime_type: str
    file_size: int
    page_count: int | None
    document_type: DocumentType | None
    status: DocumentStatus
    party: str | None = None
    reference: str | None = None
    amount: float | None = None
    currency: str | None = None
    overall_confidence: float | None = None
    error_count: int = 0
    warning_count: int = 0
    error_message: str | None = None
    is_sample: bool
    uploaded_at: datetime
    processed_at: datetime | None
    approved_at: datetime | None
    job: JobProgress | None = None
    # Where the search words were found, when the list is a search result.
    match: str | None = None


class UploadAccepted(BaseModel):
    filename: str
    document: DocumentSummary


class UploadRejected(BaseModel):
    filename: str
    code: str
    message: str
    details: Any | None = None


class UploadResponse(BaseModel):
    accepted: list[UploadAccepted]
    rejected: list[UploadRejected]


class IdList(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=500)


class DeletedResponse(BaseModel):
    deleted: int


class ReprocessRequest(BaseModel):
    document_type: DocumentType | Literal["auto"] | None = Field(
        None, description="Force a type, or 'auto' to detect again. Omit to keep the current choice."
    )
    language: Literal["auto", "en", "fr", "ar"] | None = None


class Attempt(ApiModel):
    id: int
    attempt_number: int
    status: str
    trigger: str
    stage: str
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    duration_ms: int | None
    engine: str | None
    error_code: str | None
    error_details: str | None


class PageInfo(BaseModel):
    page_number: int
    width: float
    height: float
    method: str
    word_count: int
    ocr_confidence: float | None
    straightened: bool


class PageText(BaseModel):
    page_number: int
    method: str
    text: str


class SamplesResponse(BaseModel):
    added: int
    already_present: int
    document_ids: list[str]
