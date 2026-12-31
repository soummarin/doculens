"""Northwind purchase orders: generated PDFs, all in one layout."""

import re

from evaluation.remote import fetch
from evaluation.sources.base import Source, pick
from evaluation.truth import TrueField, Truth

BASE = "https://huggingface.co/datasets/AyoubChLin/northwind_PurchaseOrders/resolve/main"
COUNT = 10


def select() -> list[dict]:
    numbers = pick([str(n) for n in range(10248, 10448)], COUNT, "northwind")
    return [
        {"id": f"northwind-{n}", "url": f"{BASE}/purchase_orders_{n}.pdf", "number": n, "split": "dev"} for n in numbers
    ]


def download(entries: list[dict]):
    for entry in entries:
        yield entry, fetch(entry["url"]), None


def convert(entry: dict, _: object) -> Truth:
    import pymupdf

    from evaluation.paths import DATA

    # The publisher gives no separate labels. The order of the text in this one layout is fixed, so the
    # three header values can be read by position, without any of DocuLens's own code.
    with pymupdf.open(DATA / entry["file"]) as document:
        lines = [line.strip() for line in document[0].get_text().split("\n")]
    start = lines.index("Customer Name") + 1
    number, issued, customer = lines[start : start + 3]
    assert number == entry["number"] and re.fullmatch(r"\d{4}-\d\d-\d\d", issued)
    return Truth(
        id=entry["id"],
        source="northwind",
        split="test",
        category="public_synthetic",
        file=entry["file"],
        document_type="purchase_order",
        language="en",
        fields={
            "po_number": TrueField(number, number),
            "issue_date": TrueField(issued, issued),
            "buyer": TrueField(customer, customer),
            "total_amount": TrueField(None),
        },
        group="northwind",
        provenance="Read by position from the only layout in the dataset",
    )


NORTHWIND = Source(
    name="northwind",
    title="Northwind purchase orders (one layout)",
    category="public_synthetic",
    licence="Apache-2.0",
    licence_url="https://www.apache.org/licenses/LICENSE-2.0",
    home="https://huggingface.co/datasets/AyoubChLin/northwind_PurchaseOrders",
    notes="This began as a test set. DocuLens found none of its 30 values, because the heading says “Purchase Orders” and the rule only knew the singular. "
    "That was fixed with these documents in view, so they now count as development documents. Ten documents in one layout are closer to one example than to ten.",
    select=select,
    download=download,
    convert=convert,
)
