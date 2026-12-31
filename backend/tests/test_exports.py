"""Exported files are opened and read back, not just requested."""

import csv
import io
import json

import pytest
from openpyxl import load_workbook

from app.services.export.writers import safe_text
from tests import factories
from tests.conftest import SAMPLES


def read_csv(content: bytes) -> list[dict[str, str]]:
    assert content.startswith(b"\xef\xbb\xbf"), "Excel needs the byte order mark to read accents"
    return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))


@pytest.fixture
def approved(api, upload, work) -> list[str]:
    ids = [
        upload((SAMPLES / "invoice-halden-pryce.pdf").read_bytes(), "invoice.pdf")["id"],
        upload((SAMPLES / "facture-atelier-corbeau.pdf").read_bytes(), "facture été.pdf")["id"],
        upload(factories.french_contract(), "contrat.pdf")["id"],
    ]
    work()
    api.patch(
        f"/api/v1/review/{ids[0]}/fields",
        json={
            "changes": [
                {"name": "vendor_name", "value": '=HYPERLINK("http://x")'},
                {"name": "customer_name", "value": "-cmd"},
            ]
        },
    )
    for document_id in ids:
        assert api.post(f"/api/v1/review/{document_id}/approve", json={}).status_code == 200
    return ids


def bulk(api, ids: list[str], file_format: str, layout: str = "documents"):
    return api.post("/api/v1/exports", json={"document_ids": ids, "format": file_format, "layout": layout})


def test_csv(api, approved) -> None:
    response = bulk(api, approved, "csv")
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].startswith('attachment; filename="doculens-export-')
    rows = read_csv(response.content)
    assert [row["File"] for row in rows] == ["invoice.pdf", "facture été.pdf", "contrat.pdf"]
    assert (rows[1]["Vendor"], rows[1]["Total"], rows[1]["Currency"], rows[1]["Invoice date"]) == (
        "Atelier Corbeau SARL",
        "1592.4",
        "EUR",
        "2026-03-15",
    )
    assert rows[2]["Parties"] == "Atelier Bruyère; Domaine de Kervalan"
    assert rows[0]["Contract value"] == "" and rows[2]["Vendor"] == ""


def test_formulas_are_neutralised(api, approved) -> None:
    row = read_csv(bulk(api, approved[:1], "csv").content)[0]
    assert row["Vendor"].startswith("'=HYPERLINK") and row["Customer"] == "'-cmd"
    sheet = load_workbook(io.BytesIO(bulk(api, approved[:1], "xlsx").content))["Documents"]
    cells = {sheet.cell(1, c).value: sheet.cell(2, c) for c in range(1, sheet.max_column + 1)}
    assert cells["Vendor"].data_type == "s" and cells["Vendor"].value.startswith("'=")


@pytest.mark.parametrize(
    "text",
    ["=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "\r=1", "\n=1", "  =1", "\uff1d1+1", "\uff0b1", "\uff0d1", "\uff20A1"],
)
def test_every_formula_prefix_is_covered(text: str) -> None:
    assert safe_text(text).startswith("'")


def test_ordinary_text_is_untouched() -> None:
    assert [safe_text(t) for t in ("Net 30", "A-1", "فاتورة", "a=b")] == ["Net 30", "A-1", "فاتورة", "a=b"]


def test_csv_line_items(api, approved) -> None:
    rows = read_csv(bulk(api, approved, "csv", "line_items").content)
    assert len(rows) == 7
    assert (rows[0]["Reference"], rows[0]["Line"], rows[0]["Quantity"], rows[0]["Amount"]) == (
        "HP-20418",
        "1",
        "24",
        "756",
    )
    assert bulk(api, approved[2:], "csv", "line_items").json()["error"]["code"] == "nothing_to_export"


def test_json_keeps_evidence_and_corrections(api, approved) -> None:
    payload = json.loads(bulk(api, approved, "json").content)
    assert payload["document_count"] == 3 and "not calibrated" in payload["confidence_note"]
    first = payload["documents"][0]
    assert first["data"]["total_amount"] == 1571.36 and len(first["data"]["line_items"]) == 4
    assert first["data"]["payment_status"] is None
    assert first["evidence"]["vendor_name"]["corrected"] is True
    assert first["evidence"]["vendor_name"]["extracted_value"] == "Halden & Pryce Stationers LLC"
    assert first["evidence"]["total_amount"]["page"] == 1 and first["evidence"]["total_amount"]["text"]


def test_xlsx_opens_with_real_types(api, approved) -> None:
    book = load_workbook(io.BytesIO(bulk(api, approved, "xlsx").content))
    assert book.sheetnames == ["Documents", "Line items", "Evidence"]
    sheet = book["Documents"]
    header = [cell.value for cell in sheet[1]]
    row = {name: sheet.cell(3, index + 1) for index, name in enumerate(header)}
    assert row["Total"].value == 1592.4 and row["Total"].data_type == "n"
    assert row["Invoice date"].is_date and row["Invoice date"].value.year == 2026
    assert row["File"].value == "facture été.pdf"
    assert book["Line items"].max_row == 8


def test_only_approved_documents_can_be_exported_in_bulk(api, approved, upload, work) -> None:
    waiting = upload(factories.cash_receipt(), "receipt.pdf")["id"]
    work()
    response = bulk(api, [*approved, waiting], "csv")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "not_approved" and response.json()["error"]["details"] == ["receipt.pdf"]
    assert bulk(api, ["0" * 32], "csv").status_code == 404
    assert bulk(api, [], "csv").status_code == 422


def test_single_export_marks_drafts(api, processed) -> None:
    document_id = processed()["document"]["id"]
    draft = api.get(f"/api/v1/documents/{document_id}/export", params={"format": "json"})
    assert 'filename="invoice-draft.json"' in draft.headers["content-disposition"]
    assert draft.json()["documents"][0]["status"] == "needs_review"
    api.post(f"/api/v1/review/{document_id}/approve", json={})
    final = api.get(f"/api/v1/documents/{document_id}/export", params={"format": "xlsx"})
    assert 'filename="invoice.xlsx"' in final.headers["content-disposition"]


def test_unprocessed_document_has_nothing_to_export(api, upload, invoice_bytes) -> None:
    document_id = upload(invoice_bytes)["id"]
    assert api.get(f"/api/v1/documents/{document_id}/export").json()["error"]["code"] == "nothing_to_export"


def test_exports_are_logged(api, approved) -> None:
    bulk(api, approved[:1], "csv")
    entry = api.get(f"/api/v1/documents/{approved[0]}/history").json()[0]
    assert (entry["action"], entry["new_value"]) == ("exported", "CSV")
