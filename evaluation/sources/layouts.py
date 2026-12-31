"""FATURA: generated English invoices in 50 different layouts."""

import json
import re

from evaluation.remote import remote_zip
from evaluation.sources.base import Source, decimal, pick, unit_box
from evaluation.truth import TrueField, Truth

URL = "https://zenodo.org/api/records/10371464/files/FATURA2.zip/content"
FOLDER = "invoices_dataset_final"
# The publisher's own split by layout ("Strat2_Split.txt"): these ten layouts are never used for training.
TEST_LAYOUTS = (50, 7, 32, 39, 2, 12, 4, 49, 10, 25)
PER_TEST_LAYOUT = 8
WIDTH, HEIGHT = 595, 842


def select() -> list[dict]:
    entries = []
    for layout in range(1, 51):
        test = layout in TEST_LAYOUTS
        numbers = pick([str(n) for n in range(200)], PER_TEST_LAYOUT if test else 1, f"fatura-{layout}")
        entries += [
            {
                "id": f"fatura-{layout:02}-{number}",
                "member": f"Template{layout}_Instance{number}",
                "split": "test" if test else "dev",
            }
            for number in numbers
        ]
    return entries


def download(entries: list[dict]):
    archive = remote_zip(URL)
    for entry in entries:
        name = entry["member"]
        yield (
            entry,
            archive.read(f"{FOLDER}/images/{name}.jpg"),
            json.loads(archive.read(f"{FOLDER}/Annotations/Original_Format/{name}.json")),
        )


_MONEY = re.compile(r"(-?\d[\d,]*\.?\d*)\s*(\$|€|£|EUR|USD|GBP)?\s*$")
_CODES = {"$": "USD", "€": "EUR", "£": "GBP"}


def convert(entry: dict, data: dict) -> Truth:
    fields: dict[str, TrueField] = {}

    def block(name: str) -> tuple[str, list[dict]] | None:
        item = data.get(name)
        if not isinstance(item, dict) or not item.get("text"):
            return None
        (x0, y0), (x1, y1) = item["bbox"]
        # PDF coordinates start at the bottom of the page.
        return item["text"].strip(), [unit_box(x0, HEIGHT - y0, x1, HEIGHT - y1, WIDTH, HEIGHT)]

    def put(name: str, value, source: str) -> None:
        text, boxes = block(source)
        fields[name] = TrueField(value, text, page=1, evidence=text, boxes=boxes)

    if found := block("NUMBER"):
        put("invoice_number", re.split(r"[\s:#]+", found[0])[-1], "NUMBER")
    for name, source in (("invoice_date", "DATE"), ("due_date", "DUE_DATE")):
        if found := block(source):
            put(name, _date(found[0]), source)
        else:
            fields[name] = TrueField(None)
    if found := block("SELLER_NAME"):
        put("vendor_name", found[0], "SELLER_NAME")
    buyer = next((name for name in ("BUYER", "BILL_TO") if block(name)), None)
    if buyer:
        lines = [
            part.strip()
            for part in re.sub(r"^bill[ _]?to\s*:?|^buyer\s*:?", "", block(buyer)[0], flags=re.I).split("\n")
        ]
        put("customer_name", next((line for line in lines if line), None), buyer)

    currency = None
    for name, source in (("subtotal", "SUB_TOTAL"), ("tax_amount", "TAX"), ("total_amount", "TOTAL")):
        found = block(source)
        match = _MONEY.search(found[0]) if found else None
        if match:
            put(name, float(decimal(match[1].replace(",", ""))), source)
            currency = currency or _CODES.get(match[2], match[2])
        elif not found:
            fields[name] = TrueField(None)
    if "total_amount" in fields and fields["total_amount"].value is None and block("AMOUNT_DUE"):
        match = _MONEY.search(block("AMOUNT_DUE")[0])
        if match:
            put("total_amount", float(decimal(match[1].replace(",", ""))), "AMOUNT_DUE")
            currency = currency or _CODES.get(match[2], match[2])
    if currency:
        # The generator prints "$" without saying which dollar. The addresses are American.
        fields["currency"] = TrueField(currency)
    layout = entry["member"].split("_")[0]
    return Truth(
        id=entry["id"],
        source="fatura",
        split=entry["split"],
        category="public_synthetic",
        file=entry["file"],
        document_type="invoice",
        language="en",
        fields=fields,
        group=layout,
        provenance=f"FATURA original annotations, layout {layout}",
    )


def _date(text: str) -> str | None:
    from app.services.extraction.parsers import find_dates

    dates = find_dates(text)
    return dates[0].value.isoformat() if dates else None


FATURA = Source(
    name="fatura",
    title="FATURA (generated invoices, 50 layouts)",
    category="public_synthetic",
    licence="CC BY 4.0",
    licence_url="https://creativecommons.org/licenses/by/4.0/",
    home="https://zenodo.org/records/10371464",
    citation="Limam, Dhiaf, Kessentini. FATURA: A Multi-Layout Invoice Image Dataset. 2023.",
    notes="Pictures of 595 by 841 pixels, which is about 72 dpi. The amounts do not always add up.",
    select=select,
    download=download,
    convert=convert,
    measures=("classification", "fields", "evidence"),
)
