"""One processing attempt, from stored file to reviewable fields."""

import logging
import time
from collections.abc import Callable
from pathlib import Path

from PIL import Image
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import utcnow
from app.core.errors import ProcessingError
from app.models import Document, DocumentPage, ExtractedField, ExtractionResult, ProcessingJob, Review
from app.models.enums import (
    AuditAction,
    DocumentStatus,
    DocumentType,
    JobStage,
    JobStatus,
    PageMethod,
    ReviewStatus,
)
from app.services.audit.log import SYSTEM_ACTOR, record, set_status
from app.services.classification.language import detect_language
from app.services.classification.rules import Classification, classify
from app.services.extraction.engine import FieldResult, extract_fields, overall_confidence
from app.services.extraction.finders import Context
from app.services.extraction.schema import SCHEMA_VERSION, schema_for
from app.services.ingestion.storage import FileStorage
from app.services.layout import DocumentContent, Page
from app.services.local_llm.assistant import suggest_fields, suggest_type
from app.services.local_llm.client import LocalModelError, OllamaClient
from app.services.ocr.engine import OcrEngine, image_frame_count, read_image_frame
from app.services.pdf_extraction import reader
from app.services.preferences import Preferences, load_preferences
from app.services.splitting import split_warning
from app.services.validation.rules import validate

logger = logging.getLogger("doculens.pipeline")


def _attempt_prefix(job: ProcessingJob) -> str:
    """The number only matters once a document has been processed more than once."""
    return f"Attempt {job.attempt_number}: " if job.attempt_number > 1 else ""


class JobAbandoned(Exception):
    """The document was deleted, or another worker took over. Stop quietly."""


class Pipeline:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        storage: FileStorage | None = None,
        local_model: OllamaClient | None = None,
    ) -> None:
        settings = get_settings()
        self.sessions = sessions
        self.storage = storage or FileStorage()
        self.local_model = local_model or OllamaClient(settings.ollama_url, settings.ollama_timeout_seconds)
        self.on_progress: Callable[[], None] = lambda: None

    # ------------------------------------------------------------- public

    def run(self, job_id: int, worker_id: str) -> JobStatus:
        started = time.monotonic()
        document_id: str | None = None
        try:
            with self.sessions() as session:
                job = self._own(session, job_id, worker_id)
                document = job.document
                document_id = document.id
                preferences = load_preferences(session)
                path = self._source(document)
                facts = (document.mime_type, document.requested_type, document.requested_language)
            content, ocr = self._read(job_id, worker_id, document_id, path, facts[0], facts[2], preferences)
            self._extract_and_save(job_id, worker_id, content, ocr, facts[1], facts[2], preferences, started)
            return JobStatus.COMPLETED
        except JobAbandoned:
            logger.info("job_abandoned", extra={"job_id": job_id})
            with self.sessions() as session:
                if document_id and session.get(Document, document_id) is None:
                    self.storage.clear_derived(document_id)
            return JobStatus.INTERRUPTED
        except ProcessingError as exc:
            self._fail(job_id, worker_id, exc.code, exc.message, started)
        except MemoryError:
            self._fail(
                job_id,
                worker_id,
                "out_of_memory",
                "There was not enough memory to process this file. Try a smaller version.",
                started,
            )
        except Exception as exc:
            # The log gets the traceback. The user gets a sentence without internals.
            logger.exception("job_crashed", extra={"job_id": job_id, "error_type": type(exc).__name__})
            self._fail(
                job_id,
                worker_id,
                "internal_error",
                "Processing stopped because of an unexpected error. The details are in the worker log. You can try again.",
                started,
            )
        return JobStatus.FAILED

    # ------------------------------------------------------------ reading

    def _source(self, document: Document) -> Path:
        path = self.storage.path(document.stored_filename)
        if document.source_purged_at or not path.is_file():
            raise ProcessingError(
                "file_missing", "The original file is no longer stored, so it cannot be processed again."
            )
        return path

    def _read(
        self,
        job_id: int,
        worker_id: str,
        document_id: str,
        path: Path,
        mime: str,
        language: str | None,
        preferences: Preferences,
    ) -> tuple[DocumentContent, OcrEngine]:
        engine = OcrEngine(preferences.ocr_languages, language)
        self.storage.clear_derived(document_id)
        pages: list[Page] = []
        warnings: list[dict] = []
        is_pdf = mime == "application/pdf"
        total = reader.page_count(path) if is_pdf else image_frame_count(path)
        limit = min(preferences.max_pages, get_settings().hard_max_pages)
        if total > limit:
            raise ProcessingError(
                "too_many_pages",
                f"This file has {total} pages and the limit is {limit}. You can change the limit in Settings.",
            )
        self._progress(job_id, worker_id, JobStage.READING, done=0, total=total)

        unreadable: list[int] = []
        for index in range(total):
            page = reader.read_native_page(path, index) if is_pdf else None
            if page is None or not reader.has_usable_text(page):
                if page is not None and not engine.available:
                    # Keep whatever text the page has and say what is missing.
                    page.method = PageMethod.NATIVE if page.word_count else PageMethod.NONE
                    unreadable.append(index + 1)
                else:
                    image = (
                        reader.render_page(path, index, dpi=get_settings().ocr_dpi)
                        if is_pdf
                        else read_image_frame(path, index)
                    )
                    result = engine.read(image, index + 1)
                    page = result.page
                    self._keep_page_image(document_id, index + 1, result.image)
            pages.append(page)
            self._progress(job_id, worker_id, JobStage.READING, done=index + 1, total=total)

        if len(unreadable) == total:
            engine.require_available()  # Nothing could be read at all: explain and stop.
        if unreadable:
            listed = ", ".join(map(str, unreadable))
            warnings.append(
                {
                    "code": "ocr_unavailable",
                    "message": f"Page {listed} looks scanned but OCR is not available, so its text is missing. {engine.status.message}",
                }
            )
        warnings += engine.warnings.values()
        content = DocumentContent(pages, warnings=warnings)
        if content.word_count == 0:
            raise ProcessingError(
                "no_text", "No readable text was found. The page may be blank, upside down or too faint to read."
            )
        weak = [p.number for p in pages if p.ocr_confidence is not None and p.ocr_confidence < 0.7]
        if weak:
            warnings.append(
                {
                    "code": "low_ocr_quality",
                    "message": f"OCR was unsure about page {', '.join(map(str, weak))}. Compare the values with the page carefully.",
                }
            )
        content.language = language or detect_language(content.text)
        return content, engine

    def _keep_page_image(self, document_id: str, number: int, image: Image.Image) -> None:
        """Save the straightened page, so highlights line up with what the reviewer sees."""
        target = self.storage.page_image(document_id, number)
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        shown = image.convert("RGB")
        shown.thumbnail((2400, 3200))
        shown.save(target, "JPEG", quality=84, optimize=True)

    # --------------------------------------------------------- extraction

    def _extract_and_save(
        self,
        job_id: int,
        worker_id: str,
        content: DocumentContent,
        ocr: OcrEngine,
        requested_type: str | None,
        requested_language: str | None,
        preferences: Preferences,
        started: float,
    ) -> None:
        self._progress(job_id, worker_id, JobStage.CLASSIFYING)
        model = self._usable_model(preferences, content)
        classification, model_used = self._classify(content, requested_type, model, job_id, worker_id)
        if several := split_warning(content.pages):
            content.warnings.append(several)

        self._progress(job_id, worker_id, JobStage.EXTRACTING)
        ctx = Context(content, content.language, preferences.default_currency, preferences.day_first)
        schema = schema_for(classification.type)
        fields = extract_fields(classification.type, ctx)
        if model:
            self._progress(job_id, worker_id, JobStage.LOCAL_MODEL)
            try:
                outcome = suggest_fields(self.local_model, model, ctx, schema, fields)
                fields = [outcome.fields.get(item.name, item) for item in fields]
                model_used = model_used or bool(outcome.fields)
                if outcome.rejected:
                    content.warnings.append(
                        {
                            "code": "model_suggestions_rejected",
                            "message": "1 local model suggestion was left out because the model quoted no line of the document that contains it."
                            if outcome.rejected == 1
                            else f"{outcome.rejected} local model suggestions were left out because the model quoted no line of the document that contains them.",
                        }
                    )
            except LocalModelError as exc:
                content.warnings.append(
                    {"code": "local_model_failed", "message": f"{exc} The built-in rules were used instead."}
                )

        engine = "rules"
        if model_used:
            engine += f" + {model}"
        self._progress(job_id, worker_id, JobStage.SAVING)
        self._save(job_id, worker_id, content, classification, fields, engine, ocr, started)

    def _usable_model(self, preferences: Preferences, content: DocumentContent) -> str | None:
        if not (preferences.local_model_enabled and preferences.local_model):
            return None
        status = self.local_model.status()
        if status.running and any(item.name == preferences.local_model for item in status.models):
            return preferences.local_model
        reason = (
            f"The model {preferences.local_model} is not installed."
            if status.running
            else (status.message or "Ollama is not running.")
        )
        content.warnings.append(
            {"code": "local_model_failed", "message": f"{reason} The built-in rules were used instead."}
        )
        return None

    def _classify(
        self, content: DocumentContent, requested: str | None, model: str | None, job_id: int, worker_id: str
    ) -> tuple[Classification, bool]:
        if requested:
            return Classification(
                DocumentType(requested), 1.0, "manual", [{"label": "Chosen by a person", "points": None}]
            ), False
        result = classify(content)
        if result.uncertain and model:
            self._progress(job_id, worker_id, JobStage.LOCAL_MODEL)
            try:
                suggestion = suggest_type(self.local_model, model, content)
            except LocalModelError as exc:
                content.warnings.append(
                    {"code": "local_model_failed", "message": f"{exc} The built-in rules were used to choose the type."}
                )
            else:
                if suggestion and suggestion.confidence > result.confidence:
                    return suggestion, True
        return result, False

    # ------------------------------------------------------------- saving

    def _save(
        self,
        job_id: int,
        worker_id: str,
        content: DocumentContent,
        classification: Classification,
        fields: list[FieldResult],
        engine: str,
        ocr: OcrEngine,
        started: float,
    ) -> None:
        values = {item.name: item.value for item in fields}
        issues = validate(classification.type, values)
        now = utcnow()
        with self.sessions() as session, session.begin():
            job = self._own(session, job_id, worker_id)
            document = job.document

            document.pages.clear()
            session.flush()
            for page in content.pages:
                document.pages.append(
                    DocumentPage(
                        page_number=page.number,
                        width=page.width,
                        height=page.height,
                        method=page.method,
                        text=page.text,
                        word_count=page.word_count,
                        ocr_confidence=page.ocr_confidence,
                        corrected_image=page.corrected_image,
                    )
                )
            result = ExtractionResult(
                document_id=document.id,
                job_id=job.id,
                schema_version=SCHEMA_VERSION,
                document_type=classification.type,
                extraction_engine=engine,
                raw_extracted_text=content.text,
                structured_data=values,
                overall_confidence=overall_confidence(classification.type, fields),
                warnings=content.warnings,
                error_count=sum(i.severity == "error" for i in issues),
                warning_count=sum(i.severity == "warning" for i in issues),
            )
            for position, item in enumerate(fields):
                result.fields.append(
                    ExtractedField(
                        field_name=item.name,
                        position=position,
                        field_value=item.value,
                        original_value=item.value,
                        confidence=item.confidence,
                        confidence_factors=item.factors or [],
                        page_number=item.page,
                        evidence_text=item.evidence,
                        evidence_coordinates=item.boxes,
                        extraction_method=item.method,
                    )
                )
            session.add(result)

            for review in document.reviews:
                if review.review_status in {ReviewStatus.PENDING, ReviewStatus.IN_PROGRESS}:
                    review.review_status = ReviewStatus.SUPERSEDED
            session.add(Review(document_id=document.id, review_status=ReviewStatus.PENDING))

            document.document_type = classification.type
            document.classification_method = classification.method
            document.classification_confidence = classification.confidence
            document.classification_signals = classification.signals
            document.detected_language = content.language
            document.page_count = len(content.pages)
            document.processed_at = now
            document.reviewed_at = document.approved_at = None
            document.error_code = document.error_message = None

            job.status = JobStatus.COMPLETED
            job.stage = JobStage.DONE
            job.completed_at = now
            job.duration_ms = round((time.monotonic() - started) * 1000)
            job.engine = f"{engine}, {ocr.name}" if content.uses_ocr else engine
            found = sum(item.value is not None for item in fields)
            record(
                session,
                AuditAction.PROCESSED,
                actor=SYSTEM_ACTOR,
                document=document,
                new=classification.type.value,
                note=f"{_attempt_prefix(job)}{found} of {len(fields)} fields found",
            )
            set_status(session, document, DocumentStatus.NEEDS_REVIEW)
            document_id = document.id
        logger.info(
            "job_completed",
            extra={
                "job_id": job_id,
                "document_id": document_id,
                "type": classification.type.value,
                "pages": len(content.pages),
                "duration_ms": round((time.monotonic() - started) * 1000),
            },
        )

    def _fail(self, job_id: int, worker_id: str, code: str, message: str, started: float) -> None:
        with self.sessions() as session, session.begin():
            try:
                job = self._own(session, job_id, worker_id)
            except JobAbandoned:
                return
            job.status = JobStatus.FAILED
            job.completed_at = utcnow()
            job.duration_ms = round((time.monotonic() - started) * 1000)
            job.error_code, job.error_details = code, message
            document = job.document
            document.error_code, document.error_message = code, message
            document.processed_at = job.completed_at
            record(
                session,
                AuditAction.PROCESSING_FAILED,
                actor=SYSTEM_ACTOR,
                document=document,
                note=f"{_attempt_prefix(job)}{message}",
            )
            set_status(session, document, DocumentStatus.FAILED)
        logger.warning("job_failed", extra={"job_id": job_id, "code": code})

    # -------------------------------------------------------- bookkeeping

    @staticmethod
    def _own(session: Session, job_id: int, worker_id: str) -> ProcessingJob:
        job = session.get(ProcessingJob, job_id, populate_existing=True)
        if job is None or job.status != JobStatus.PROCESSING or job.worker_id != worker_id:
            raise JobAbandoned
        return job

    def _progress(
        self, job_id: int, worker_id: str, stage: JobStage, *, done: int | None = None, total: int | None = None
    ) -> None:
        with self.sessions() as session, session.begin():
            job = self._own(session, job_id, worker_id)
            job.stage = stage
            job.heartbeat_at = utcnow()
            if done is not None:
                job.pages_done = done
            if total is not None:
                job.pages_total = total
        self.on_progress()
