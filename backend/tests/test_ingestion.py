"""What is allowed in, and what happens to it."""

import io
from pathlib import Path

import pymupdf
import pytest
from PIL import Image

from app.core.security import clean_display_name
from tests import factories
from tests.conftest import SAMPLES

PNG = factories.encode(Image.new("RGB", (400, 400), "white"), "PNG")


def send(api, content: bytes, name: str, mime: str = "application/octet-stream", **form):
    return api.post("/api/v1/documents", files={"files": (name, io.BytesIO(content), mime)}, data=form)


def rejection(response) -> str:
    assert response.status_code == 422, response.text
    return response.json()["rejected"][0]["code"]


def test_upload_is_stored_under_a_generated_name(api, workspace: Path, invoice_bytes: bytes) -> None:
    response = send(api, invoice_bytes, "../../etc/passwd.pdf", "application/pdf")
    document = response.json()["accepted"][0]["document"]
    assert document["filename"] == "passwd.pdf"
    assert document["status"] == "queued"
    stored = list((workspace / "files").iterdir())
    assert len(stored) == 1
    assert stored[0].name != "passwd.pdf" and stored[0].suffix == ".pdf"
    assert stored[0].read_bytes() == invoice_bytes
    assert stored[0].stat().st_mode & 0o077 == 0, "only the owner can read originals"


@pytest.mark.parametrize(
    ("content", "name", "mime", "code"),
    [
        (b"hello", "notes.txt", "text/plain", "unsupported_type"),
        (b"MZ\x90\x00 program", "invoice.pdf", "application/pdf", "content_mismatch"),
        (b"<html><script>alert(1)</script></html>", "photo.png", "image/png", "content_mismatch"),
        (PNG, "photo.pdf", "application/pdf", "content_mismatch"),
        (PNG, "photo.png", "text/html", "content_mismatch"),
        (b"", "empty.pdf", "application/pdf", "empty_file"),
        (b"%PDF-1.7 and then nothing useful", "broken.pdf", "application/pdf", "pdf_unreadable"),
        (PNG[: len(PNG) // 2], "cut.png", "image/png", "damaged_file"),
        (factories.encode(Image.new("RGB", (20, 20)), "PNG"), "tiny.png", "image/png", "image_too_small"),
    ],
)
def test_bad_files_are_refused_and_leave_nothing_behind(api, workspace: Path, content, name, mime, code) -> None:
    assert rejection(send(api, content, name, mime)) == code
    assert list((workspace / "files").iterdir()) == []
    assert api.get("/api/v1/documents").json()["total"] == 0


@pytest.mark.parametrize(
    ("fmt", "name"), [("PNG", "a.png"), ("JPEG", "a.jpg"), ("JPEG", "a.JPEG"), ("TIFF", "a.tif"), ("TIFF", "a.tiff")]
)
def test_every_supported_image_format_is_accepted(api, fmt: str, name: str) -> None:
    content = factories.encode(Image.new("RGB", (300, 300), "white"), fmt)
    assert send(api, content, name).status_code == 201


def test_password_protected_pdf_is_refused(api) -> None:
    document = pymupdf.open(stream=factories.plain_letter(), filetype="pdf")
    locked = document.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="u")
    assert rejection(send(api, locked, "locked.pdf")) == "pdf_encrypted"


def test_pdf_with_scripts_is_refused(api) -> None:
    document = pymupdf.open(stream=factories.plain_letter(), filetype="pdf")
    xref = document.get_new_xref()
    document.update_object(xref, "<</S/JavaScript/JS(app.alert\\(1\\))>>")
    document.xref_set_key(document.pdf_catalog(), "OpenAction", f"{xref} 0 R")
    assert rejection(send(api, document.tobytes(), "script.pdf")) == "active_content"


def test_size_limit_comes_from_settings(api, workspace: Path) -> None:
    preferences = api.get("/api/v1/settings").json()["preferences"]
    api.put("/api/v1/settings", json={**preferences, "max_upload_mb": 1})
    big = factories.encode(Image.effect_noise((1400, 1400), 90).convert("RGB"), "PNG")
    assert len(big) > 1024 * 1024
    assert rejection(send(api, big, "big.png")) == "too_large"
    assert list((workspace / "files").iterdir()) == []


def test_page_limit_comes_from_settings(api) -> None:
    preferences = api.get("/api/v1/settings").json()["preferences"]
    api.put("/api/v1/settings", json={**preferences, "max_pages": 1})
    assert rejection(send(api, factories.two_page_invoice(), "two.pdf")) == "too_many_pages"


def test_duplicates_are_reported_and_can_be_forced(api, invoice_bytes: bytes) -> None:
    first = send(api, invoice_bytes, "one.pdf").json()["accepted"][0]["document"]
    second = send(api, invoice_bytes, "two.pdf")
    assert rejection(second) == "duplicate"
    assert second.json()["rejected"][0]["details"] == {"document_id": first["id"], "filename": "one.pdf"}
    assert send(api, invoice_bytes, "two.pdf", allow_duplicate="true").status_code == 201


def test_batch_reports_each_file_separately(api, invoice_bytes: bytes) -> None:
    files = [
        ("files", ("good.pdf", io.BytesIO(invoice_bytes), "application/pdf")),
        ("files", ("bad.pdf", io.BytesIO(b"no"), "application/pdf")),
    ]
    response = api.post("/api/v1/documents", files=files)
    assert response.status_code == 201
    body = response.json()
    assert [a["filename"] for a in body["accepted"]] == ["good.pdf"]
    assert [(r["filename"], r["code"]) for r in body["rejected"]] == [("bad.pdf", "content_mismatch")]


def test_multipage_tiff_counts_its_pages(upload) -> None:
    frames = [Image.new("L", (300, 300), shade) for shade in (255, 250, 245)]
    data = factories.encode(frames[0], "TIFF", save_all=True, append_images=frames[1:])
    assert upload(data, "scan.tiff", "image/tiff")["page_count"] == 3


@pytest.mark.parametrize(
    ("given", "shown"),
    [
        ("..\\..\\boot.ini", "boot.ini"),
        ("a/b/c.pdf", "c.pdf"),
        (".hidden.pdf", "hidden.pdf"),
        ("", "document"),
        (None, "document"),
        ("in\x00voice\n.pdf", "invoice.pdf"),
        ("evil\u202efdp.exe", "evilfdp.exe"),
        ("فاتورة.pdf", "فاتورة.pdf"),
    ],
)
def test_display_names_are_cleaned(given, shown) -> None:
    assert clean_display_name(given) == shown


def test_long_names_keep_their_extension() -> None:
    name = clean_display_name("x" * 400 + ".pdf")
    assert len(name) <= 200 and name.endswith(".pdf")


def test_samples_load_once_through_the_normal_path(api, work) -> None:
    first = api.post("/api/v1/documents/samples").json()
    assert first["added"] == len(list(SAMPLES.iterdir())) == 8
    assert api.post("/api/v1/documents/samples").json() == {"added": 0, "already_present": 8, "document_ids": []}
    listed = api.get("/api/v1/documents").json()["items"]
    assert all(
        item["is_sample"] and item["status"] == "queued" and item["overall_confidence"] is None for item in listed
    )
