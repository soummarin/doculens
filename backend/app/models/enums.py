"""Closed vocabularies used in the database, the API and the interface."""

from enum import StrEnum


class DocumentType(StrEnum):
    INVOICE = "invoice"
    RECEIPT = "receipt"
    PURCHASE_ORDER = "purchase_order"
    CONTRACT = "contract"
    INSURANCE_CLAIM = "insurance_claim"
    OTHER = "other"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    QUEUED = "queued"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"


class JobStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    # The worker stopped mid-run. A new attempt replaces the interrupted one.
    INTERRUPTED = "interrupted"


class JobTrigger(StrEnum):
    UPLOAD = "upload"
    REPROCESS = "reprocess"
    RECOVERY = "recovery"


class JobStage(StrEnum):
    WAITING = "waiting"
    READING = "reading"
    CLASSIFYING = "classifying"
    EXTRACTING = "extracting"
    LOCAL_MODEL = "local_model"
    SAVING = "saving"
    DONE = "done"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    APPROVED = "approved"
    REJECTED = "rejected"
    # Replaced by a newer processing attempt before a decision was made.
    SUPERSEDED = "superseded"


class PageMethod(StrEnum):
    NATIVE = "native"
    OCR = "ocr"
    NONE = "none"


class AuditAction(StrEnum):
    UPLOADED = "uploaded"
    STATUS_CHANGED = "status_changed"
    PROCESSED = "processed"
    PROCESSING_FAILED = "processing_failed"
    REPROCESS_REQUESTED = "reprocess_requested"
    FIELD_CORRECTED = "field_corrected"
    APPROVED = "approved"
    REJECTED = "rejected"
    REOPENED = "reopened"
    EXPORTED = "exported"
    DOWNLOADED = "downloaded"
    DELETED = "deleted"
    RETENTION_APPLIED = "retention_applied"
    SETTINGS_CHANGED = "settings_changed"
    WORKSPACE_CLEARED = "workspace_cleared"


ACTIVE_JOB_STATUSES = (JobStatus.QUEUED, JobStatus.PROCESSING)
REVIEWABLE_STATUSES = (DocumentStatus.NEEDS_REVIEW, DocumentStatus.APPROVED, DocumentStatus.REJECTED)
IN_PROGRESS_STATUSES = (DocumentStatus.UPLOADED, DocumentStatus.QUEUED, DocumentStatus.PROCESSING)
