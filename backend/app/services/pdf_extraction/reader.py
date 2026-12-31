"""Native PDF text extraction and page rendering with PyMuPDF."""

import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pymupdf
from PIL import Image

from app.core.errors import ProcessingError
from app.services.layout import Page, Word, build_lines, normalize_token

# MuPDF keeps global state, so calls are serialised when the API serves pages from several threads.
_LOCK = threading.RLock()
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

MIN_NATIVE_CHARACTERS = 20
_UNREADABLE = re.compile(r"[\ufffd\ue000-\uf8ff\x00-\x08]")


@contextmanager
def open_pdf(path: Path) -> Iterator[pymupdf.Document]:
    with _LOCK:
        try:
            document = pymupdf.open(path, filetype="pdf")
        except Exception as exc:
            raise ProcessingError("pdf_unreadable", "This PDF is damaged and cannot be opened.") from exc
        try:
            if document.needs_pass:
                raise ProcessingError(
                    "pdf_encrypted", "This PDF is password protected. Remove the password and upload it again."
                )
            if document.page_count == 0:
                raise ProcessingError("pdf_empty", "This PDF contains no pages.")
            yield document
        finally:
            document.close()


def page_count(path: Path) -> int:
    with open_pdf(path) as document:
        return document.page_count


def read_native_page(path: Path, index: int) -> Page:
    """Extract the words a PDF page carries. An image-only page returns few or none."""
    with open_pdf(path) as document:
        try:
            page = document[index]
            raw = page.get_text("words", sort=False)
            matrix = page.rotation_matrix
            rect = page.rect
        except Exception as exc:
            raise ProcessingError("pdf_page_unreadable", f"Page {index + 1} of this PDF is damaged.") from exc

        words: list[Word] = []
        for x0, y0, x1, y1, text, *_ in raw:
            token = normalize_token(text)
            if not token:
                continue
            box = pymupdf.Rect(x0, y0, x1, y1) * matrix
            box.normalize()
            words.append(Word(token, box.x0, box.y0, box.x1, box.y1, index + 1))
    return Page(
        number=index + 1,
        width=rect.width,
        height=rect.height,
        lines=build_lines(words, index + 1, ocr=False),
        method="native",
    )


def has_usable_text(page: Page) -> bool:
    """Decide whether native text can be trusted or the page has to be read with OCR."""
    text = page.text
    visible = re.sub(r"\s", "", text)
    if len(visible) < MIN_NATIVE_CHARACTERS:
        return False
    # Fonts without a character map extract as replacement or private-use glyphs.
    return len(_UNREADABLE.findall(visible)) / len(visible) < 0.1


def render_page(path: Path, index: int, *, dpi: int | None = None, width: int | None = None) -> Image.Image:
    with open_pdf(path) as document:
        try:
            page = document[index]
            zoom = (width / page.rect.width) if width else (dpi or 144) / 72
            # Keep a poster-sized page from exhausting memory.
            limit = 6000 / max(page.rect.width, page.rect.height)
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(min(zoom, limit), min(zoom, limit)), alpha=False)
            return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        except Exception as exc:
            raise ProcessingError(
                "pdf_page_unreadable", f"Page {index + 1} of this PDF could not be rendered."
            ) from exc
