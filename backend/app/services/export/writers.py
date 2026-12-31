"""CSV, JSON and XLSX writers.

Text that a spreadsheet would run as a formula is neutralised. Numbers stay
numbers, so a negative amount is still a negative amount.
"""

import csv
import io
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.services.extraction.schema import SCHEMAS, FieldType

# The wide forms count too: a spreadsheet set to Japanese or Chinese reads them as the plain ones.
_FORMULA = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_SCALAR = {
    FieldType.TEXT,
    FieldType.MULTILINE,
    FieldType.DATE,
    FieldType.AMOUNT,
    FieldType.CURRENCY,
    FieldType.TEXT_LIST,
}


@dataclass
class ExportField:
    name: str
    label: str
    type: FieldType
    value: Any
    original_value: Any
    confidence: float | None
    method: str | None
    page: int | None
    evidence: str | None
    corrected: bool
    corrected_by: str | None


@dataclass
class ExportDocument:
    id: str
    filename: str
    type: str
    type_label: str
    status: str
    uploaded_at: datetime
    approved_at: datetime | None
    reviewer: str | None
    engine: str
    fields: list[ExportField] = field(default_factory=list)

    def value(self, name: str) -> Any:
        return next((item.value for item in self.fields if item.name == name), None)


def safe_text(value: str) -> str:
    """Prefix anything a spreadsheet would treat as a formula (CWE-1236)."""
    text = _ILLEGAL.sub("", value)
    return f"'{text}" if text.lstrip(" ").startswith(_FORMULA) or text.startswith(_FORMULA) else text


def cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int | float):
        return value
    if isinstance(value, list):
        return safe_text("; ".join(str(item) for item in value))
    return safe_text(str(value))


# ------------------------------------------------------------------ tables

_BASE = [("File", "filename"), ("Document type", "type_label"), ("Status", "status")]


def document_table(documents: Sequence[ExportDocument]) -> tuple[list[str], list[list[Any]]]:
    """One row per document. Columns are the fields of the types present, merged by label."""
    present = {document.type for document in documents}
    columns: dict[str, str] = {}
    for kind, schema in SCHEMAS.items():
        if kind.value in present:
            for spec in schema.fields:
                if spec.type in _SCALAR:
                    columns.setdefault(spec.name, spec.label)
    header = (
        [label for label, _ in _BASE] + list(columns.values()) + ["Uploaded", "Approved", "Reviewed by", "Document ID"]
    )
    rows = [
        [cell(getattr(document, name)) for _, name in _BASE]
        + [cell(document.value(name)) for name in columns]
        + [_day(document.uploaded_at), _day(document.approved_at), cell(document.reviewer), document.id]
        for document in documents
    ]
    return header, rows


def item_table(documents: Sequence[ExportDocument]) -> tuple[list[str], list[list[Any]]]:
    header = [
        "File",
        "Document type",
        "Reference",
        "Line",
        "Code",
        "Description",
        "Quantity",
        "Unit price",
        "Amount",
        "Currency",
        "Document ID",
    ]
    rows = []
    for document in documents:
        reference_field = SCHEMAS[document.type].reference_field
        reference = document.value(reference_field) if reference_field else None
        for index, item in enumerate(document.value("line_items") or [], start=1):
            rows.append(
                [
                    cell(document.filename),
                    document.type_label,
                    cell(reference),
                    index,
                    cell(item.get("code")),
                    cell(item.get("description")),
                    cell(item.get("quantity")),
                    cell(item.get("unit_price")),
                    cell(item.get("amount")),
                    cell(document.value("currency")),
                    document.id,
                ]
            )
    return header, rows


def evidence_table(documents: Sequence[ExportDocument]) -> tuple[list[str], list[list[Any]]]:
    header = [
        "File",
        "Field",
        "Value",
        "Estimated confidence",
        "Method",
        "Page",
        "Evidence",
        "Corrected",
        "Corrected by",
        "Value before correction",
    ]
    rows = []
    for document in documents:
        for item in document.fields:
            rows.append(
                [
                    cell(document.filename),
                    item.label,
                    cell(_flat(item.value)),
                    cell(item.confidence),
                    cell(item.method),
                    cell(item.page),
                    cell(item.evidence),
                    cell(item.corrected),
                    cell(item.corrected_by),
                    cell(_flat(item.original_value)) if item.corrected else "",
                ]
            )
    return header, rows


def _flat(value: Any) -> Any:
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return json.dumps(value, ensure_ascii=False)
    return value


def _day(value: datetime | None) -> str:
    return value.date().isoformat() if value else ""


# ----------------------------------------------------------------- formats


def to_csv(documents: Sequence[ExportDocument], layout: str) -> bytes:
    header, rows = item_table(documents) if layout == "line_items" else document_table(documents)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    # The byte order mark makes Excel read accents and Arabic correctly.
    return buffer.getvalue().encode("utf-8-sig")


def to_json(documents: Sequence[ExportDocument], exported_at: datetime) -> bytes:
    payload = {
        "exported_at": exported_at.isoformat(),
        "document_count": len(documents),
        "confidence_note": "Confidence values are heuristic estimates, not calibrated probabilities.",
        "documents": [
            {
                "id": document.id,
                "filename": document.filename,
                "document_type": document.type,
                "status": document.status,
                "uploaded_at": document.uploaded_at.isoformat(),
                "approved_at": document.approved_at.isoformat() if document.approved_at else None,
                "reviewed_by": document.reviewer,
                "extraction_engine": document.engine,
                "data": {item.name: item.value for item in document.fields},
                "evidence": {
                    item.name: {
                        "confidence": item.confidence,
                        "method": item.method,
                        "page": item.page,
                        "text": item.evidence,
                        "corrected": item.corrected,
                        **(
                            {"corrected_by": item.corrected_by, "extracted_value": item.original_value}
                            if item.corrected
                            else {}
                        ),
                    }
                    for item in document.fields
                    if item.value is not None or item.corrected
                },
            }
            for document in documents
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def to_xlsx(documents: Sequence[ExportDocument]) -> bytes:
    book = Workbook()
    book.remove(book.active)
    _sheet(book, "Documents", *document_table(documents))
    header, rows = item_table(documents)
    if rows:
        _sheet(book, "Line items", header, rows)
    _sheet(book, "Evidence", *evidence_table(documents))
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _sheet(book: Workbook, title: str, header: list[str], rows: list[list[Any]]) -> None:
    sheet = book.create_sheet(title)
    sheet.append(header)
    for row in rows:
        sheet.append([_excel_value(value) for value in row])
    for column, label in enumerate(header, start=1):
        head = sheet.cell(1, column)
        head.font = Font(bold=True)
        head.fill = PatternFill("solid", fgColor="EFEAE1")
        head.alignment = Alignment(vertical="center")
        longest = max([len(label), *(len(str(row[column - 1]).split("\n")[0]) for row in rows)], default=10)
        sheet.column_dimensions[get_column_letter(column)].width = min(max(longest + 2, 10), 48)
    for cells in sheet.iter_rows(min_row=2):
        for item in cells:
            if isinstance(item.value, str):
                # Never let openpyxl store text as a formula.
                item.data_type = "s"
                item.alignment = Alignment(vertical="top", wrap_text="\n" in item.value)
            elif isinstance(item.value, float):
                item.number_format = "#,##0.00"
            elif isinstance(item.value, date):
                item.number_format = "yyyy-mm-dd"
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions


def _excel_value(value: Any) -> Any:
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return value
    # Cells are limited to 32,767 characters.
    return value[:32000] if isinstance(value, str) else (None if value == "" else value)
