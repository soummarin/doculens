"""Listing, searching, viewing and deleting."""

import io

import pytest
from PIL import Image

from tests import factories
from tests.conftest import SAMPLES

D = "/api/v1/documents"


@pytest.fixture
def library(api, upload, work) -> dict[str, str]:
    documents = {
        "invoice": (SAMPLES / "invoice-halden-pryce.pdf").read_bytes(),
        "order": factories.french_order(),
        "contract": factories.french_contract(),
        "receipt": factories.cash_receipt(),
        "letter": factories.plain_letter(),
    }
    ids = {name: upload(content, f"{name}.pdf")["id"] for name, content in documents.items()}
    work()
    return ids


def names(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [item["filename"].removesuffix(".pdf") for item in response.json()["items"]]


def test_filters_sorting_and_pages(api, library) -> None:
    assert names(api.get(D)) == ["letter", "receipt", "contract", "order", "invoice"]
    assert names(api.get(D, params={"sort": "name", "order": "asc"})) == [
        "contract",
        "invoice",
        "letter",
        "order",
        "receipt",
    ]
    assert set(names(api.get(D, params={"type": ["invoice", "receipt"]}))) == {"invoice", "receipt"}
    assert names(api.get(D, params={"status": "approved"})) == []
    page = api.get(D, params={"page": 2, "page_size": 2}).json()
    assert (page["total"], page["pages"], len(page["items"])) == (5, 3, 2)
    assert api.get(D, params={"sort": "password"}).status_code == 422
    assert api.get(D, params={"page_size": 100000}).status_code == 422


def test_date_filter_uses_whole_local_days(api, library) -> None:
    from datetime import UTC, datetime, timedelta

    today = datetime.now(UTC).date()
    assert len(names(api.get(D, params={"processed_from": today, "processed_to": today}))) == 5
    assert names(api.get(D, params={"processed_from": today + timedelta(days=2)})) == []


def test_search_reads_the_document_text(api, library) -> None:
    result = api.get(D, params={"q": "voltaire lormont"})
    assert names(result) == ["order"]
    assert "Voltaire" in result.json()["items"][0]["match"] or "Lormont" in result.json()["items"][0]["match"]
    assert names(api.get(D, params={"q": "HP-20418"})) == ["invoice"]
    assert names(api.get(D, params={"q": "receipt.pdf"})) == ["receipt"]
    assert names(api.get(D, params={"q": "100%_nothing"})) == [], "wildcards are ordinary characters"
    assert names(api.get(D, params={"q": "'; DROP TABLE documents; --"})) == []


def test_search_finds_corrected_values(api, library) -> None:
    api.patch(
        f"/api/v1/review/{library['invoice']}/fields", json={"changes": [{"name": "vendor_name", "value": "Zephyrine"}]}
    )
    assert names(api.get(D, params={"q": "zephyrine"})) == ["invoice"]


@pytest.mark.parametrize(
    ("value", "typed"), [("Zéphyrine Élan", "ZÉPHYRINE élan"), ("شركة النخيل", "النخيل"), ('The "Old" Mill', "old")]
)
def test_search_works_in_every_language(api, library, value: str, typed: str) -> None:
    change = {"changes": [{"name": "vendor_name", "value": value}]}
    assert api.patch(f"/api/v1/review/{library['invoice']}/fields", json=change).status_code == 200
    assert "invoice" in names(api.get(D, params={"q": typed}))


def test_search_finds_an_amount_with_or_without_separators(api, library) -> None:
    assert names(api.get(D, params={"q": "1,571.36"})) == ["invoice"]
    assert names(api.get(D, params={"q": "1571.36"})) == ["invoice"]


def test_page_images(api, library) -> None:
    response = api.get(f"{D}/{library['invoice']}/pages/1/image", params={"width": 600})
    assert response.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(response.content)).width == 600
    assert api.get(f"{D}/{library['invoice']}/pages/2/image").status_code == 404
    assert api.get(f"{D}/{library['invoice']}/pages/1/image", params={"width": 99999}).status_code == 422


def test_download_is_an_attachment_with_the_original_name_and_bytes(api, upload, invoice_bytes) -> None:
    document = upload(invoice_bytes, 'facture "été"; x.pdf')
    response = api.get(f"{D}/{document['id']}/file")
    assert response.content == invoice_bytes
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;") and "%C3%A9t%C3%A9" in disposition
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in response.headers["content-security-policy"]


def test_source_text_is_kept_by_page(api, library) -> None:
    pages = api.get(f"{D}/{library['letter']}/text").json()
    assert len(pages) == 1 and pages[0]["method"] == "native" and "planting plan" in pages[0]["text"]


def test_delete_removes_files_and_data_but_keeps_a_log_entry(api, library, workspace, session) -> None:
    from app.models import AuditLog, DocumentPage, ExtractedField, ExtractionResult, ProcessingJob, Review

    assert api.delete(f"{D}/{library['invoice']}").json() == {"deleted": 1}
    assert api.get(f"{D}/{library['invoice']}").status_code == 404
    rest = [library[name] for name in ("order", "contract", "receipt", "letter")]
    assert api.post(f"{D}/delete", json={"document_ids": rest}).json() == {"deleted": 4}
    assert list((workspace / "files").iterdir()) == []
    for table in (DocumentPage, ProcessingJob, ExtractionResult, ExtractedField, Review):
        assert session.query(table).count() == 0, table.__name__
    deletions = session.query(AuditLog).filter_by(action="deleted").all()
    assert {entry.document_name for entry in deletions} == {f"{name}.pdf" for name in library}
    assert api.post(f"{D}/delete", json={"document_ids": rest}).status_code == 404
