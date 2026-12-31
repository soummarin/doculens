"""CORU / ReceiptSense: photographed Arabic and English receipts from Egypt."""

import json
import re
from decimal import Decimal

from evaluation.remote import remote_zip
from evaluation.sources.base import Source, decimal, pick, slash_date, unit_box
from evaluation.truth import TextLine, TrueField, Truth

BASE = "https://huggingface.co/datasets/abdoelsayed/CORU/resolve/b032b74f26346da8c4c090d37079b51adbadcb6d"
DEV, TEST = 40, 100
LINES_DEV, LINES_TEST = 150, 400
_ARABIC = re.compile(r"[\u0600-\u06ff]")
_OF = r"(?: (?:of|on|for) (?:the|this) (?:transaction|receipt|purchase|order|invoice|sale|bill))?"
# Which question answers which field. Only questions with one possible meaning are used.
QUESTIONS = {
    "merchant": r"what is the (?:name of the (?:store|restaurant|company|shop|cafe|pharmacy|supermarket|merchant)|(?:store|restaurant|company|merchant|shop)(?:'s)? name)",
    "transaction_date": rf"what is the (?:(?:transaction|order|purchase|receipt|invoice) )?date{_OF}|what date was the (?:transaction|purchase)",
    "total_amount": rf"what (?:is|was) the (?:grand )?total(?: amount)?(?: due| paid)?{_OF}",
    "subtotal": rf"what (?:is|was) the sub-?total(?: amount)?{_OF}",
    "tax_amount": rf"what (?:is|was) the (?:total |sales )?(?:vat|tax)(?: amount| value)?(?: \(14%\))?{_OF}",
    "receipt_number": r"what is the (?:receipt|transaction|order|invoice|slip|check|bill|ticket) number",
    "payment_method": r"what (?:is|was) the payment method(?: used)?|what payment method was used",
    "currency": r"what currency is used|what is the currency(?: used)?",
}
_POUNDS = re.compile(r"\bEGP\b|\bL\.?\s?E\b\.?|E£|جنيه|ج\.?\s?م", re.IGNORECASE)
KINDS = {"0": "merchant", "1": "transaction_date", "2": "total_amount", "3": "receipt_number"}


def _receipts(archive) -> list[str]:
    # The other names are pictures from elsewhere, without the consent the publisher describes.
    names = {info.filename for info in archive.infolist()}
    return sorted(
        name[5:-5]
        for name in names
        if re.fullmatch(r"test/[0-9a-f]{8}-[0-9a-f-]{27}\.json", name) and name.replace(".json", ".jpg") in names
    )


def select() -> list[dict]:
    archive = remote_zip(f"{BASE}/QA/test.zip")
    chosen = []
    for name in pick(_receipts(archive), 2 * (DEV + TEST), "coru"):
        try:
            json.loads(archive.read(f"test/{name}.json"))
        except ValueError:
            continue  # A few label files are damaged.
        chosen.append(name)
        if len(chosen) == DEV + TEST:
            break
    return [
        {"id": f"coru-{i:03}", "member": name, "split": "dev" if i < DEV else "test"} for i, name in enumerate(chosen)
    ]


def download(entries: list[dict]):
    answers = remote_zip(f"{BASE}/QA/test.zip")
    boxes = {}
    if entries:
        for part in ("test", "val", "train"):
            archive = remote_zip(f"{BASE}/Receipt/{part}.zip")
            for info in archive.infolist():
                boxes.setdefault(info.filename.rsplit("/", 1)[-1], (archive, info.filename))
    for entry in entries:
        name = entry["member"]
        located = boxes.get(f"{name}.txt")
        labels = located[0].read(located[1]).decode() if located else ""
        yield (
            entry,
            answers.read(f"test/{name}.jpg"),
            {"qa": json.loads(answers.read(f"test/{name}.json")), "boxes": labels},
        )


def pounds(text: str) -> Decimal | None:
    """Egyptian receipts print 1,134.21, 634,00 and, from some tills, 150.000 with three decimals."""
    digits = re.sub(r"[^\d.,-]", "", _POUNDS.sub("", text)).strip(".,")
    if re.search(r",\d{2}$", digits):
        digits = digits.replace(".", "").replace(",", ".")
    return decimal(digits.replace(",", ""))


def convert(entry: dict, data: dict) -> Truth:
    found: dict[str, list[str]] = {}
    arabic = sum(bool(_ARABIC.search(str(item.get("answer")))) for item in data["qa"])
    for item in data["qa"]:
        question = str(item.get("question", "")).strip().rstrip("?").strip().lower()
        answer = str(item.get("answer") or "").strip()
        for name, pattern in QUESTIONS.items():
            if (
                answer
                and answer.lower() not in {"n/a", "none", "not specified", "unknown"}
                and re.fullmatch(pattern, question)
            ):
                found.setdefault(name, []).append(answer)
    boxes: dict[str, list[dict]] = {}
    for row in data["boxes"].splitlines():
        parts = row.split()
        if len(parts) == 5 and parts[0] in KINDS:
            x, y, w, h = (float(part) for part in parts[1:])
            boxes.setdefault(KINDS[parts[0]], []).append(unit_box(x - w / 2, y - h / 2, x + w / 2, y + h / 2, 1, 1))

    fields: dict[str, TrueField] = {}
    for name in ("total_amount", "subtotal", "tax_amount"):
        values = {pounds(raw) for raw in found.get(name, []) if "%" not in raw} - {None}
        if len(values) == 1:  # Two different answers cannot be scored.
            fields[name] = TrueField(float(values.pop()), found[name][0])
    dates = {slash_date(raw, "dmy") or _long_date(raw) for raw in found.get("transaction_date", [])}
    if len(dates) == 1 and None not in dates:
        fields["transaction_date"] = TrueField(dates.pop(), found["transaction_date"][0])
    if found.get("merchant"):
        fields["merchant"] = TrueField(found["merchant"][0], found["merchant"][0], found["merchant"][1:])
    if found.get("receipt_number"):
        numbers = [raw.lstrip("#: ") for raw in found["receipt_number"]]
        fields["receipt_number"] = TrueField(numbers[0], numbers[0], numbers[1:])
    if found.get("payment_method"):
        fields["payment_method"] = TrueField(found["payment_method"][0], found["payment_method"][0])
    money = " ".join(
        raw for name in ("total_amount", "subtotal", "tax_amount", "currency") for raw in found.get(name, [])
    )
    if _POUNDS.search(money):
        fields["currency"] = TrueField("EGP", "EGP")
    for name, value in fields.items():
        value.boxes = boxes.get(name, [])
        value.page = 1
    return Truth(
        id=entry["id"],
        source="coru",
        split=entry["split"],
        category="real_photo",
        file=entry["file"],
        document_type="receipt",
        language="ar" if arabic >= 2 else "en",
        fields=fields,
        provenance="CORU QA/test answers and Receipt key-information boxes. Dates are read day first, as printed in Egypt.",
        notes=f"{arabic} of {len(data['qa'])} answers contain Arabic",
    )


def _long_date(text: str) -> str | None:
    from app.services.extraction.parsers import find_dates

    match = re.search(r"([A-Za-z]{3,9})\s?(\d{1,2})'(\d{2})|(\d{1,2})\s?([A-Za-z]{3,9})'(\d{2})", text)
    if match:  # Oct 01'17 and 19Jun'22
        month, day, year = (match[1], match[2], match[3]) if match[1] else (match[5], match[4], match[6])
        text = f"{day} {month} 20{year}"
    dates = find_dates(text.replace(",", ""))
    return dates[0].value.isoformat() if len(dates) == 1 else None


CORU = Source(
    name="coru",
    title="CORU / ReceiptSense (receipt photos, Egypt)",
    category="real_photo",
    licence="CC BY 4.0",
    licence_url="https://creativecommons.org/licenses/by/4.0/",
    home="https://huggingface.co/datasets/abdoelsayed/CORU",
    citation="Abdallah et al. CORU: Comprehensive Post-OCR Parsing and Receipt Understanding Dataset. 2024.",
    notes="The answers contain some mistakes of their own. They were not corrected.",
    select=select,
    download=download,
    convert=convert,
    measures=("classification", "fields", "evidence"),
)


# ------------------------------------------------------------- single lines


def select_lines() -> list[dict]:
    entries = []
    for part, split, count in (("val", "dev", LINES_DEV), ("test", "test", LINES_TEST)):
        archive = remote_zip(f"{BASE}/OCR/{part}.zip")
        names = {info.filename for info in archive.infolist()}
        pairs = [name[:-4] for name in names if name.endswith(".txt") and f"{name[:-4]}.jpg" in names]
        entries += [
            {"id": f"coru-line-{split}-{i:03}", "part": part, "member": name, "split": split}
            for i, name in enumerate(pick(pairs, count, "coru-lines"))
        ]
    return entries


def download_lines(entries: list[dict]):
    for part in ("val", "test"):
        wanted = [entry for entry in entries if entry["part"] == part]
        if wanted:
            archive = remote_zip(f"{BASE}/OCR/{part}.zip")
            for entry in wanted:
                yield entry, archive.read(f"{entry['member']}.jpg"), archive.read(f"{entry['member']}.txt").decode()


def convert_line(entry: dict, label: str) -> Truth | None:
    try:
        words = [str(word) for word in json.loads(label)]
    except ValueError:
        return None
    text = " ".join(words).strip()
    if not re.search(r"\w", text):
        return None
    return Truth(
        id=entry["id"],
        source="coru-lines",
        split=entry["split"],
        category="real_photo",
        file=entry["file"],
        document_type=None,
        language="ar" if _ARABIC.search(text) else "en",
        lines=[TextLine(1, text, unit_box(0, 0, 1, 1, 1, 1))],
        provenance="CORU OCR subset, one cropped line per picture",
    )


CORU_LINES = Source(
    name="coru-lines",
    title="CORU OCR (single receipt lines, Egypt)",
    category="real_photo",
    licence="CC BY 4.0",
    licence_url="https://creativecommons.org/licenses/by/4.0/",
    home="https://huggingface.co/datasets/abdoelsayed/CORU",
    citation=CORU.citation,
    select=select_lines,
    download=download_lines,
    convert=convert_line,
    measures=("ocr",),
)
