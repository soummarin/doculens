"""Relational schema."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime, utcnow
from app.models.enums import (
    DocumentStatus,
    DocumentType,
    JobStage,
    JobStatus,
    JobTrigger,
    PageMethod,
    ReviewStatus,
)


def _one_of(column: str, enum: type) -> str:
    values = ", ".join(f"'{member.value}'" for member in enum)
    return f"{column} IN ({values})"


def new_id() -> str:
    return uuid.uuid4().hex


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(_one_of("processing_status", DocumentStatus), name="status_valid"),
        CheckConstraint(f"document_type IS NULL OR {_one_of('document_type', DocumentType)}", name="type_valid"),
        CheckConstraint("file_size >= 0", name="size_positive"),
        Index("ix_documents_status_uploaded", "processing_status", "uploaded_at"),
        Index("ix_documents_type_uploaded", "document_type", "uploaded_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_filename: Mapped[str] = mapped_column(String(64), unique=True)
    mime_type: Mapped[str] = mapped_column(String(64))
    file_size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    page_count: Mapped[int | None] = mapped_column(Integer)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)

    # What the person asked for. Null means "detect it".
    requested_type: Mapped[str | None] = mapped_column(String(32))
    requested_language: Mapped[str | None] = mapped_column(String(8))

    # What processing found.
    document_type: Mapped[str | None] = mapped_column(String(32))
    classification_method: Mapped[str | None] = mapped_column(String(32))
    classification_confidence: Mapped[float | None] = mapped_column(Float)
    classification_signals: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    detected_language: Mapped[str | None] = mapped_column(String(8))

    processing_status: Mapped[str] = mapped_column(String(20), default=DocumentStatus.UPLOADED)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)

    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Set when the retention policy removed the original but kept the extracted data.
    source_purged_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    pages: Mapped[list["DocumentPage"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DocumentPage.page_number",
    )
    jobs: Mapped[list["ProcessingJob"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ProcessingJob.attempt_number",
    )
    results: Mapped[list["ExtractionResult"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True, order_by="ExtractionResult.id"
    )
    reviews: Mapped[list["Review"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True, order_by="Review.id"
    )


class DocumentPage(Base):
    """Source text and geometry of one page, replaced on every processing attempt."""

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number", name="uq_document_pages_document_page"),
        CheckConstraint(_one_of("method", PageMethod), name="method_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    page_number: Mapped[int] = mapped_column(Integer)
    width: Mapped[float] = mapped_column(Float)
    height: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(12))
    text: Mapped[str] = mapped_column(Text, default="")
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    # True when OCR straightened or rotated the page, so the viewer shows the corrected image.
    corrected_image: Mapped[bool] = mapped_column(Boolean, default=False)

    document: Mapped[Document] = relationship(back_populates="pages")


class ProcessingJob(Base):
    """One attempt at processing a document. Reprocessing adds a row; it never reuses one."""

    __tablename__ = "processing_jobs"
    __table_args__ = (
        UniqueConstraint("document_id", "attempt_number", name="uq_processing_jobs_document_attempt"),
        CheckConstraint(_one_of("status", JobStatus), name="status_valid"),
        CheckConstraint(_one_of("trigger", JobTrigger), name="trigger_valid"),
        Index("ix_processing_jobs_status_created", "status", "created_at"),
        Index("ix_processing_jobs_completed", "completed_at"),
        # The database itself guarantees a document is never queued or processed twice at once.
        Index(
            "uq_processing_jobs_one_active",
            "document_id",
            unique=True,
            sqlite_where=text("status IN ('queued', 'processing')"),
            postgresql_where=text("status IN ('queued', 'processing')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    attempt_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=JobStatus.QUEUED)
    trigger: Mapped[str] = mapped_column(String(16), default=JobTrigger.UPLOAD)
    stage: Mapped[str] = mapped_column(String(24), default=JobStage.WAITING)
    pages_done: Mapped[int] = mapped_column(Integer, default=0)
    pages_total: Mapped[int | None] = mapped_column(Integer)
    worker_id: Mapped[str | None] = mapped_column(String(120))
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    engine: Mapped[str | None] = mapped_column(String(120))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_details: Mapped[str | None] = mapped_column(Text)

    document: Mapped[Document] = relationship(back_populates="jobs")


class ExtractionResult(Base):
    __tablename__ = "extraction_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("processing_jobs.id", ondelete="SET NULL"))
    schema_version: Mapped[str] = mapped_column(String(12))
    document_type: Mapped[str] = mapped_column(String(32))
    extraction_engine: Mapped[str] = mapped_column(String(120))
    raw_extracted_text: Mapped[str] = mapped_column(Text)
    structured_data: Mapped[dict[str, Any]] = mapped_column(JSON)
    overall_confidence: Mapped[float | None] = mapped_column(Float)
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # Kept in step with the current values so lists can show it without re-validating.
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    document: Mapped[Document] = relationship(back_populates="results")
    fields: Mapped[list["ExtractedField"]] = relationship(
        back_populates="result", cascade="all, delete-orphan", passive_deletes=True, order_by="ExtractedField.position"
    )


class ExtractedField(Base):
    __tablename__ = "extracted_fields"
    __table_args__ = (
        UniqueConstraint("extraction_result_id", "field_name", name="uq_extracted_fields_result_name"),
        CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="confidence_range"),
        Index("ix_extracted_fields_corrected", "is_corrected", "field_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    extraction_result_id: Mapped[int] = mapped_column(
        ForeignKey("extraction_results.id", ondelete="CASCADE"), index=True
    )
    field_name: Mapped[str] = mapped_column(String(64))
    position: Mapped[int] = mapped_column(Integer, default=0)
    field_value: Mapped[Any | None] = mapped_column(JSON)
    # What the engine produced, before any human correction.
    original_value: Mapped[Any | None] = mapped_column(JSON)
    confidence: Mapped[float | None] = mapped_column(Float)
    confidence_factors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    page_number: Mapped[int | None] = mapped_column(Integer)
    evidence_text: Mapped[str | None] = mapped_column(Text)
    evidence_coordinates: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    extraction_method: Mapped[str | None] = mapped_column(String(40))
    is_corrected: Mapped[bool] = mapped_column(Boolean, default=False)
    corrected_by: Mapped[str | None] = mapped_column(String(120))
    corrected_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    result: Mapped[ExtractionResult] = relationship(back_populates="fields")


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (CheckConstraint(_one_of("review_status", ReviewStatus), name="status_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    reviewer: Mapped[str | None] = mapped_column(String(120))
    review_status: Mapped[str] = mapped_column(String(16), default=ReviewStatus.PENDING)
    comments: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    document: Mapped[Document] = relationship(back_populates="reviews")


class AuditLog(Base):
    """Append-only history. It outlives the document it describes."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_document_time", "document_id", "timestamp"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    document_name: Mapped[str | None] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(32), index=True)
    field_name: Mapped[str | None] = mapped_column(String(64))
    previous_value: Mapped[Any | None] = mapped_column(JSON)
    new_value: Mapped[Any | None] = mapped_column(JSON)
    note: Mapped[str | None] = mapped_column(Text)
    performed_by: Mapped[str] = mapped_column(String(120))
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class WorkspacePreferences(Base):
    """A single row holding the validated preferences document."""

    __tablename__ = "workspace_preferences"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    values: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class WorkerHeartbeat(Base):
    """Lets the API report whether a worker is really running."""

    __tablename__ = "worker_heartbeats"

    worker_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
