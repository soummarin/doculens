"""Decide whether an uploaded file is what it claims to be, before anything keeps it.

Checks, in order: extension, leading bytes, agreement between the two and the
declared type, then a real parse with size limits. A name or a header is never
enough.
"""

from dataclasses import dataclass
from pathlib import Path

import pymupdf
from PIL import Image

from app.core.config import get_settings
from app.core.errors import InvalidFileError, ProcessingError
from app.services.pdf_extraction.reader import open_pdf


@dataclass(frozen=True)
class FileKind:
    mime: str
    extension: str
    label: str
    suffixes: tuple[str, ...]
    declared: tuple[str, ...]


PDF = FileKind("application/pdf", "pdf", "PDF", (".pdf",), ("application/pdf", "application/x-pdf"))
PNG = FileKind("image/png", "png", "PNG", (".png",), ("image/png",))
JPEG = FileKind("image/jpeg", "jpg", "JPEG", (".jpg", ".jpeg"), ("image/jpeg", "image/jpg", "image/pjpeg"))
TIFF = FileKind("image/tiff", "tiff", "TIFF", (".tif", ".tiff"), ("image/tiff", "image/tiff-fx"))
KINDS = (PDF, PNG, JPEG, TIFF)
# Browsers and command-line tools send these when they do not know the type.
_UNDECLARED = {"", "application/octet-stream", "binary/octet-stream"}

Image.MAX_IMAGE_PIXELS = None  # Replaced by the explicit megapixel check below.


@dataclass(frozen=True)
class FileFacts:
    kind: FileKind
    page_count: int


def sniff(head: bytes) -> FileKind | None:
    if head.startswith(b"%PDF-"):
        return PDF
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if head.startswith(b"\xff\xd8\xff"):
        return JPEG
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return TIFF
    return None


def inspect_file(path: Path, filename: str, declared_type: str | None, *, max_pages: int) -> FileFacts:
    suffix = Path(filename).suffix.lower()
    by_name = next((kind for kind in KINDS if suffix in kind.suffixes), None)
    if by_name is None:
        shown = suffix.lstrip(".").upper() or "This file type"
        raise InvalidFileError(
            f"{shown} files are not supported. Upload a PDF, PNG, JPG or TIFF.", code="unsupported_type"
        )
    with path.open("rb") as handle:
        head = handle.read(16)
    if not head:
        raise InvalidFileError("This file is empty.", code="empty_file")
    actual = sniff(head)
    if actual is None:
        raise InvalidFileError(
            f"This file is named like a {by_name.label} but its contents are something else.", code="content_mismatch"
        )
    if actual is not by_name:
        raise InvalidFileError(
            f"This file is named like a {by_name.label} but it is really a {actual.label}. Rename it and upload it again.",
            code="content_mismatch",
        )
    declared = (declared_type or "").split(";")[0].strip().lower()
    if declared not in _UNDECLARED and declared not in actual.declared:
        raise InvalidFileError(
            "The declared file type does not match the contents of the file.", code="content_mismatch"
        )
    pages = _inspect_pdf(path) if actual is PDF else _inspect_image(path, actual, max_pages)
    if pages > max_pages:
        raise InvalidFileError(
            f"This file has {pages} pages. The limit is {max_pages}, which you can change in Settings.",
            code="too_many_pages",
        )
    return FileFacts(actual, pages)


def _inspect_pdf(path: Path) -> int:
    try:
        with open_pdf(path) as document:
            if _has_active_content(document):
                raise InvalidFileError(
                    "This PDF contains scripts or launch actions, so it was refused. Print it to a new PDF and upload that.",
                    code="active_content",
                )
            return document.page_count
    except ProcessingError as exc:
        raise InvalidFileError(exc.message, code=exc.code) from exc


def _has_active_content(document: pymupdf.Document) -> bool:
    """Look for JavaScript and program-launch actions in the object table."""
    for xref in range(1, min(document.xref_length(), 50_000)):
        try:
            kind, value = document.xref_get_key(xref, "S")
            if kind == "name" and value in {"/JavaScript", "/Launch"}:
                return True
            if document.xref_get_key(xref, "JS")[0] != "null":
                return True
            for parent in ("OpenAction/S", "AA/O/S", "Names/JavaScript"):
                kind, value = document.xref_get_key(xref, parent)
                if value in {"/JavaScript", "/Launch"} or (parent == "Names/JavaScript" and kind != "null"):
                    return True
        except Exception:  # A broken object cannot run anything.
            continue
    return False


def _inspect_image(path: Path, kind: FileKind, max_pages: int) -> int:
    limit = get_settings().max_image_megapixels
    try:
        with Image.open(path) as image:
            if image.format not in {"PNG", "JPEG", "MPO", "TIFF"}:
                raise InvalidFileError("This image format is not supported.", code="unsupported_type")
            frames = getattr(image, "n_frames", 1) if kind is TIFF else 1
            if frames > max_pages:
                return frames  # Refused by the caller, without looking at every page.
            for index in range(frames):
                if frames > 1:
                    image.seek(index)
                if image.width * image.height > limit * 1_000_000:
                    raise InvalidFileError(f"This image is larger than {limit} megapixels.", code="image_too_large")
                if min(image.size) < 50:
                    raise InvalidFileError("This image is too small to read.", code="image_too_small")
        with Image.open(path) as image:
            image.load()  # A truncated file fails here, not later in the worker.
            return frames
    except (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError) as exc:
        raise InvalidFileError(f"This {kind.label} is damaged and cannot be opened.", code="damaged_file") from exc
