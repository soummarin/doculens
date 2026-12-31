"""CORD v2: photographed receipts from Indonesian shops and restaurants."""

import json
import re
from decimal import Decimal

from evaluation.remote import fetch, fetch_json
from evaluation.sources.base import Source, decimal, unit_box
from evaluation.truth import TextLine, TrueField, Truth

ROWS = "https://datasets-server.huggingface.co/rows?dataset=naver-clova-ix%2Fcord-v2&config=default&split={split}&offset={offset}&length={length}"
DEV, TEST = 40, 100


def select() -> list[dict]:
    return [{"id": f"cord-dev-{i:03}", "part": "validation", "row": i, "split": "dev"} for i in range(DEV)] + [
        {"id": f"cord-test-{i:03}", "part": "test", "row": i, "split": "test"} for i in range(TEST)
    ]


def download(entries: list[dict]):
    for part in ("validation", "test"):
        wanted = {entry["row"]: entry for entry in entries if entry["part"] == part}
        for offset in range(0, max(wanted, default=-1) + 1, 20):
            page = fetch_json(ROWS.format(split=part, offset=offset, length=20))
            for item in page["rows"]:
                if item["row_idx"] in wanted:
                    row = item["row"]
                    yield wanted[item["row_idx"]], fetch(row["image"]["src"]), json.loads(row["ground_truth"])


def rupiah(text: str) -> Decimal | None:
    """Rupiah have no cents: 60.000 and 60,000 are both sixty thousand, 60.000,00 as well."""
    digits = re.sub(r"[^\d.,-]", "", text or "")
    digits = re.sub(r"[.,]\d{2}$", "", digits)
    return decimal(digits.replace(".", "").replace(",", ""))


def _single(block, name: str) -> str | None:
    """A value that is annotated once. Two different answers cannot be scored."""
    blocks = block if isinstance(block, list) else [block]
    values = {str(b[name]) for b in blocks if isinstance(b, dict) and b.get(name)}
    return values.pop() if len(values) == 1 else None


def convert(entry: dict, data: dict) -> Truth:
    parsed, size = data["gt_parse"], data["meta"]["image_size"]
    width, height = size["width"], size["height"]
    boxes: dict[str, list[dict]] = {}
    lines: list[TextLine] = []
    for line in data["valid_line"]:
        quads = [(word["quad"], word) for word in line["words"]]
        xs = [quad[f"x{i}"] for quad, _ in quads for i in range(1, 5)]
        ys = [quad[f"y{i}"] for quad, _ in quads for i in range(1, 5)]
        lines.append(
            TextLine(
                1,
                " ".join(word["text"] for word in line["words"]),
                unit_box(min(xs), min(ys), max(xs), max(ys), width, height),
            )
        )
        for quad, word in quads:
            if not word["is_key"]:
                qx, qy = [quad[f"x{i}"] for i in range(1, 5)], [quad[f"y{i}"] for i in range(1, 5)]
                boxes.setdefault(line["category"], []).append(
                    unit_box(min(qx), min(qy), max(qx), max(qy), width, height)
                )

    fields: dict[str, TrueField] = {}
    for name, block, key in (
        ("total_amount", "total", "total_price"),
        ("subtotal", "sub_total", "subtotal_price"),
        ("tax_amount", "sub_total", "tax_price"),
    ):
        content = parsed.get(block) or {}
        raw = _single(content, key)
        category = f"{block}.{key}"
        value = rupiah(raw) if raw else None
        if value is not None:
            fields[name] = TrueField(float(value), raw, page=1, boxes=boxes.get(category, []))
        elif category not in boxes:
            fields[name] = TrueField(None)
    menu = parsed.get("menu") or []
    prices = [
        rupiah(str(item.get("price"))) for item in (menu if isinstance(menu, list) else [menu]) if item.get("price")
    ]
    if prices and None not in prices:
        fields["line_items"] = TrueField([{"amount": float(price)} for price in prices])
    # The currency is rarely printed. Another one would be wrong, none at all is right.
    fields["currency"] = TrueField(None, alternatives=["IDR"])
    return Truth(
        id=entry["id"],
        source="cord",
        split=entry["split"],
        category="real_photo",
        file=entry["file"],
        document_type="receipt",
        language="id",
        fields=fields,
        lines=lines,
        provenance="CORD v2 ground_truth, annotated by Clova AI. Shop names are blurred by the publisher.",
    )


CORD = Source(
    name="cord",
    title="CORD v2 (receipt photos, Indonesia)",
    category="real_photo",
    licence="CC BY 4.0",
    licence_url="https://creativecommons.org/licenses/by/4.0/",
    home="https://github.com/clovaai/cord",
    citation="Park et al. CORD: A Consolidated Receipt Dataset for Post-OCR Parsing. 2019.",
    notes="Indonesian is not a language DocuLens supports. Labels such as TOTAL and SUBTOTAL are mostly English.",
    select=select,
    download=download,
    convert=convert,
    measures=("classification", "fields", "ocr", "evidence"),
)
