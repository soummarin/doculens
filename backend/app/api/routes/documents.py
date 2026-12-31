"""Upload, list, open, download, delete and reprocess documents."""

import io
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image, ImageOps
from sqlalchemy import select

from app.api.deps import PreferencesDep, SessionDep, StorageDep, ZoneDep
from app.api.downloads import attachment
from app.core.database import forget_deleted
from app.core.errors import AppError, ConflictError, NotFoundError, ProcessingError
from app.core.security import clean_display_name
from app.models import AuditLog, Document
from app.models.enums import AuditAction, DocumentStatus, DocumentType, JobTrigger
from app.repositories.documents import DocumentFilter, get_document, list_documents, summarise
from app.repositories.jobs import enqueue
from app.schemas.common import AuditEntry, Page
from app.schemas.documents import (
    Attempt,
    DeletedResponse,
    DocumentSummary,
    IdList,
    PageText,
    ReprocessRequest,
    SamplesResponse,
    UploadAccepted,
    UploadRejected,
    UploadResponse,
)
from app.services.audit.log import record
from app.services.export.service import export
from app.services.ingestion.service import UploadOptions, ingest, load_samples
from app.services.lifecycle import delete_documents
from app.services.ocr.engine import flatten
from app.services.pdf_extraction.reader import render_page
from app.services.reporting import day_start
from app.services.review import audit_entries

router = APIRouter(prefix="/documents", tags=["documents"])
MAX_FILES = 50


@router.post(
    "", response_model=UploadResponse, status_code=status.HTTP_201_CREATED, summary="Upload one or more documents"
)
def upload(
    session: SessionDep,
    storage: StorageDep,
    preferences: PreferencesDep,
    response: Response,
    files: Annotated[list[UploadFile], File(description="PDF, PNG, JPG or TIFF files")],
    document_type: Annotated[DocumentType | None, Form()] = None,
    language: Annotated[Literal["en", "fr", "ar"] | None, Form()] = None,
    allow_duplicate: Annotated[bool, Form()] = False,
) -> UploadResponse:
    """Each file is accepted or rejected on its own, with a reason. Accepted files are queued."""
    if len(files) > MAX_FILES:
        raise AppError(f"Upload at most {MAX_FILES} files at a time.", code="too_many_files")
    options = UploadOptions(document_type, language, allow_duplicate)
    accepted: list[UploadAccepted] = []
    rejected: list[UploadRejected] = []
    for upload_file in files:
        name = clean_display_name(upload_file.filename)
        try:
            document = ingest(
                session, storage, preferences, upload_file.file, upload_file.filename, upload_file.content_type, options
            )
        except AppError as exc:
            rejected.append(UploadRejected(filename=name, code=exc.code, message=exc.message, details=exc.details))
        else:
            accepted.append(UploadAccepted(filename=name, document=summarise(session, [document])[0]))
    if not accepted:
        response.status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    return UploadResponse(accepted=accepted, rejected=rejected)


@router.get("", response_model=Page[DocumentSummary], summary="List and search documents")
def index(
    session: SessionDep,
    zone: ZoneDep,
    q: Annotated[str | None, Query(max_length=200, description="Search names and extracted text")] = None,
    type: Annotated[list[DocumentType] | None, Query()] = None,
    status: Annotated[list[DocumentStatus] | None, Query()] = None,
    processed_from: date | None = None,
    processed_to: date | None = None,
    id: Annotated[list[str] | None, Query(max_length=200)] = None,
    sort: Literal["uploaded", "processed", "name", "type", "status", "size"] = "uploaded",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 20,
) -> Page[DocumentSummary]:
    query = (q or "").strip() or None
    criteria = DocumentFilter(
        query=query,
        types=type or (),
        statuses=status or (),
        processed_from=day_start(processed_from, zone) if processed_from else None,
        processed_to=day_start(processed_to + timedelta(days=1), zone) if processed_to else None,
        ids=id or (),
    )
    documents, total = list_documents(
        session, criteria, sort=sort, descending=order == "desc", page=page, page_size=page_size
    )
    return Page(
        items=summarise(session, documents, query),
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, -(-total // page_size)),
    )


@router.post("/samples", response_model=SamplesResponse, summary="Load the fictional sample documents")
def samples(session: SessionDep, storage: StorageDep, preferences: PreferencesDep) -> SamplesResponse:
    added, present = load_samples(session, storage, preferences)
    if not added and not present:
        raise NotFoundError(
            "The sample documents are missing. Create them with: ./doculens samples", code="samples_missing"
        )
    return SamplesResponse(added=len(added), already_present=present, document_ids=[document.id for document in added])


@router.post("/delete", response_model=DeletedResponse, summary="Delete several documents")
def delete_many(body: IdList, session: SessionDep, storage: StorageDep, preferences: PreferencesDep) -> DeletedResponse:
    documents = session.scalars(select(Document).where(Document.id.in_(body.document_ids))).all()
    if not documents:
        raise NotFoundError("These documents were already deleted.")
    deleted = delete_documents(session, storage, documents, actor=preferences.actor)
    forget_deleted(session.get_bind())
    return DeletedResponse(deleted=deleted)


@router.get("/{document_id}", response_model=DocumentSummary, summary="Get one document")
def show(document_id: str, session: SessionDep) -> DocumentSummary:
    return summarise(session, [get_document(session, document_id)])[0]


@router.delete("/{document_id}", response_model=DeletedResponse, summary="Delete a document, its file and its data")
def delete_one(
    document_id: str, session: SessionDep, storage: StorageDep, preferences: PreferencesDep
) -> DeletedResponse:
    document = get_document(session, document_id)
    deleted = delete_documents(session, storage, [document], actor=preferences.actor)
    forget_deleted(session.get_bind())
    return DeletedResponse(deleted=deleted)


@router.get("/{document_id}/file", response_class=FileResponse, summary="Download the original file")
def original(document_id: str, session: SessionDep, storage: StorageDep, preferences: PreferencesDep) -> FileResponse:
    document = get_document(session, document_id)
    path = storage.existing_path(document.stored_filename)
    record(session, AuditAction.DOWNLOADED, actor=preferences.actor, document=document)
    session.commit()
    return FileResponse(path, media_type=document.mime_type, headers=attachment(document.original_filename))


@router.get(
    "/{document_id}/pages/{number}/image",
    summary="Render a page for the viewer",
    responses={200: {"content": {"image/jpeg": {}}}},
)
def page_image(
    document_id: str,
    number: int,
    session: SessionDep,
    storage: StorageDep,
    width: Annotated[int, Query(ge=80, le=2600)] = 1400,
) -> Response:
    document = get_document(session, document_id)
    if not 1 <= number <= (document.page_count or 0):
        raise NotFoundError("This page does not exist.")
    headers = {"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"}
    straightened = storage.page_image(document.id, number)
    try:
        if straightened.is_file():
            if width >= 1400:
                return FileResponse(straightened, media_type="image/jpeg", headers=headers)
            image = _open_scaled(straightened, 0, width)
        else:
            path = storage.existing_path(document.stored_filename)
            if document.mime_type == "application/pdf":
                image = render_page(path, number - 1, width=width)
            else:
                image = _open_scaled(path, number - 1, width)
    except (ProcessingError, OSError) as exc:
        raise ConflictError("This page cannot be displayed.", code="page_unreadable") from exc
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=86)
    return Response(buffer.getvalue(), media_type="image/jpeg", headers=headers)


def _open_scaled(path: Path, frame: int, width: int) -> Image.Image:
    with Image.open(path) as source:
        source.seek(frame)
        image = flatten(ImageOps.exif_transpose(source))
    image.thumbnail((width, width * 4))
    return image


@router.get("/{document_id}/text", response_model=list[PageText], summary="Get the source text of every page")
def text(document_id: str, session: SessionDep) -> list[PageText]:
    document = get_document(session, document_id)
    return [PageText(page_number=page.page_number, method=page.method, text=page.text) for page in document.pages]


@router.get("/{document_id}/attempts", response_model=list[Attempt], summary="List processing attempts, newest first")
def attempts(document_id: str, session: SessionDep) -> list[Attempt]:
    return [Attempt.model_validate(job) for job in reversed(get_document(session, document_id).jobs)]


@router.get("/{document_id}/history", response_model=list[AuditEntry], summary="Get the audit trail of a document")
def history(document_id: str, session: SessionDep) -> list[AuditEntry]:
    get_document(session, document_id)
    entries = session.scalars(
        select(AuditLog)
        .where(AuditLog.document_id == document_id)
        .order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
        .limit(500)
    ).all()
    return audit_entries(session, entries)


@router.post(
    "/{document_id}/reprocess",
    response_model=DocumentSummary,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Process a document again",
)
def reprocess(
    document_id: str,
    session: SessionDep,
    storage: StorageDep,
    preferences: PreferencesDep,
    body: ReprocessRequest | None = None,
) -> DocumentSummary:
    """Adds a new attempt. Earlier attempts and their results are kept."""
    document = get_document(session, document_id)
    if document.source_purged_at is not None or not storage.path(document.stored_filename).is_file():
        raise ConflictError(
            "The original file is no longer stored, so it cannot be processed again.", code="file_missing"
        )
    choices = []
    if body and body.document_type is not None:
        document.requested_type = None if body.document_type == "auto" else body.document_type
        choices.append(f"type: {body.document_type}")
    if body and body.language is not None:
        document.requested_language = None if body.language == "auto" else body.language
        choices.append(f"language: {body.language}")
    record(
        session,
        AuditAction.REPROCESS_REQUESTED,
        actor=preferences.actor,
        document=document,
        note=", ".join(choices) or None,
    )
    enqueue(session, document, JobTrigger.REPROCESS, actor=preferences.actor)
    session.commit()
    return summarise(session, [document])[0]


@router.get("/{document_id}/export", summary="Export the extracted information of one document")
def export_one(
    document_id: str,
    session: SessionDep,
    preferences: PreferencesDep,
    format: Literal["csv", "json", "xlsx"] = "json",
    layout: Literal["documents", "line_items"] = "documents",
) -> Response:
    """Works before approval too: the file name then ends in ``-draft`` and the status is included."""
    get_document(session, document_id)
    result = export(session, [document_id], format, actor=preferences.actor, layout=layout, approved_only=False)
    return Response(result.content, media_type=result.media_type, headers=attachment(result.filename))
