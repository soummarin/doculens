"""Line items: ruled or borderless tables, and price-per-line receipts."""

import re
from dataclasses import dataclass
from decimal import Decimal

from app.services.extraction.confidence import Confidence
from app.services.extraction.finders import Candidate, Context
from app.services.extraction.parsers import as_number, to_decimal
from app.services.layout import Line, Word

_COLUMNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "unit_price",
        re.compile(
            r"unit\s?(?:price|cost)|price\s?/?\s?(?:each|unit)|^rate$|^price$|prix\s+unit\w*(?:\s+ht)?|^p\.?u\.?(?:\s+ht)?$|^prix$|سعر الوحدة|^السعر$",
            re.I,
        ),
    ),
    (
        "amount",
        re.compile(
            r"line\s?total|^(?:net )?amount$|^total(?: price| ht| ttc)?$|^montant(?: ht| ttc)?$|extended|^sum$|^المبلغ$|^المجموع$|^الإجمالي$",
            re.I,
        ),
    ),
    ("quantity", re.compile(r"^qty\.?$|^quantity$|^hours$|^hrs$|^units$|^qté\.?$|^quantité$|^nombre$|^الكمية$", re.I)),
    (
        "description",
        re.compile(
            r"description|^items?$|^product$|^service$|^details$|^particulars$|désignation|^article$|^libellé$|^produit$|^prestation$|^البيان$|^الوصف$|^الصنف$",
            re.I,
        ),
    ),
    (
        "code",
        re.compile(
            r"^(?:item )?(?:code|sku|ref\.?|reference|référence|réf\.?|no\.?|#|part (?:no\.?|number))$|^item (?:no\.?|number|code)$|^الرمز$",
            re.I,
        ),
    ),
    (
        "other",
        re.compile(r"^(?:vat|tva|tax|discount|remise|unit|unité)(?:\s?%)?$|^(?:tax|vat|tva) (?:rate|amount)$", re.I),
    ),
]
_STOP = re.compile(
    r"^\W*(?:sub\s?-?total|total|grand total|order total|amount due|balance|tax\b|sales tax|vat\b|tva\b|gst\b|hst\b|pst\b|discount|"
    r"shipping|freight|sous[- ]total|net à payer|montant total|المجموع|الإجمالي|المبلغ الإجمالي|الضريبة)",
    re.I,
)


@dataclass
class Column:
    kind: str
    x0: float
    x1: float


def _header_columns(line: Line) -> list[Column]:
    """Recognise a table heading. Two or more known columns are needed, one of them numeric."""
    columns: list[Column] = []
    for segment in line.segments:
        words = segment.words
        text = segment.text.strip()
        kind = next((k for k, p in _COLUMNS if p.search(text)), None) if len(text) <= 28 else None
        if kind and len(re.findall(r"\S+", text)) <= 3:
            columns.append(Column(kind, segment.box[0], segment.box[2]))
            continue
        # Headings set close together arrive as one run: try the words one or two at a time.
        index = 0
        while index < len(words):
            for size in (3, 2, 1):
                chunk = words[index : index + size]
                if len(chunk) < size:
                    continue
                joined = " ".join(w.text for w in chunk)
                kind = next((k for k, p in _COLUMNS if p.fullmatch(joined)), None)
                if kind:
                    columns.append(Column(kind, min(w.x0 for w in chunk), max(w.x1 for w in chunk)))
                    index += size - 1
                    break
            index += 1
    kinds = [col.kind for col in columns]
    if "description" in kinds and any(k in kinds for k in ("amount", "unit_price")) and len(set(kinds)) >= 2:
        return sorted(columns, key=lambda col: col.x0)
    return []


def _assign(words: list[Word], columns: list[Column], page_width: float) -> dict[str, list[Word]]:
    description = next(i for i, col in enumerate(columns) if col.kind == "description")
    left = columns[description].x0 - 0.01 * page_width
    right = columns[description + 1].x0 - 0.004 * page_width if description + 1 < len(columns) else float("inf")
    cells: dict[str, list[Word]] = {}
    for word in words:
        if left <= word.x0 < right and not (word.x1 > right and re.fullmatch(r"[\d.,$€£]+", word.text)):
            cells.setdefault("description", []).append(word)
            continue
        others = [col for col in columns if col.kind != "description"]
        if not others:
            continue

        def distance(col: Column, word: Word = word) -> tuple[float, float]:
            gap = max(col.x0 - word.x1, word.x0 - col.x1, 0.0)
            return gap, abs((col.x0 + col.x1) - (word.x0 + word.x1))

        cells.setdefault(min(others, key=distance).kind, []).append(word)
    return cells


def _number(words: list[Word] | None, ctx: Context) -> Decimal | None:
    if not words:
        return None
    text = " ".join(w.text for w in words)
    amounts = ctx.amounts(text)
    if amounts:
        return amounts[-1].value
    return to_decimal(re.sub(r"[^\d.,-]", "", text), comma_decimal=ctx.comma_decimal, whole=ctx.whole_prices)


def find_line_items(ctx: Context) -> Candidate | None:
    items: list[dict] = []
    words_used: list[Word] = []
    header_words: list[Word] = []
    columns: list[Column] = []
    checked = agreed = 0
    finished = False
    for page in ctx.content.pages:
        previous_bottom: float | None = None
        for line in page.lines:
            found = _header_columns(line)
            if found:
                columns, finished = found, False
                header_words = header_words or line.words
                previous_bottom = line.box[3]
                continue
            if not columns or finished:
                continue
            if any(_STOP.match(s.text) for s in line.segments):
                finished = bool(items)
                continue
            cells = _assign(line.words, columns, page.width)
            amount = _number(cells.get("amount"), ctx)
            unit_price = _number(cells.get("unit_price"), ctx)
            quantity = _number(cells.get("quantity"), ctx)
            description = " ".join(w.text for w in cells.get("description", []))
            gap = line.box[1] - previous_bottom if previous_bottom is not None else 0
            if description and (amount is not None or (unit_price is not None and quantity is not None)):
                item = {
                    "description": description,
                    "quantity": as_number(quantity) if quantity is not None else None,
                    "unit_price": as_number(unit_price) if unit_price is not None else None,
                    "amount": as_number(amount) if amount is not None else None,
                }
                code = " ".join(w.text for w in cells.get("code", []))
                if code:
                    item["code"] = code
                if None not in (quantity, unit_price, amount):
                    checked += 1
                    agreed += abs(quantity * unit_price - amount) <= Decimal("0.02")
                items.append(item)
                words_used += line.words
                previous_bottom = line.box[3]
            elif description and items and set(cells) == {"description"} and gap < 1.2 * page.median_height:
                items[-1]["description"] += f" {description}"
                words_used += line.words
                previous_bottom = line.box[3]
            elif items and gap > 4 * page.median_height:
                finished = True
    if not items:
        return None
    confidence = Confidence.from_method("table")
    if checked and agreed == checked:
        confidence.add("rows_agree", "Quantity times unit price matches the amount on every row", 0.14)
    elif checked:
        confidence.add(
            "rows_disagree",
            f"{checked - agreed} of {checked} rows do not multiply correctly",
            -0.2 * (checked - agreed) / checked - 0.05,
        )
    evidence = " ".join(w.text for w in header_words)
    return Candidate(items, confidence, "table", words_used, evidence, header_words).finish()


_NOT_AN_ITEM = re.compile(
    r"total|\btax\b|\bvat\b|\btva\b|\bgst\b|cash|change|card|visa|mastercard|amex|\btip\b|balance|due|tendered|paid|auth|approval|"
    r"receipt|date|\btel\b|phone|espèces|carte|rendu|monnaie|discount|remise|نقد|المجموع|الضريبة|الباقي",
    re.I,
)
_QUANTITY = re.compile(r"^(?P<qty>\d{1,3})\s*(?:[xX×*]\s*|\s(?=[^\W\d_]))(?P<rest>.*)$")


def find_receipt_items(ctx: Context) -> Candidate | None:
    """Receipts rarely have headings: an item is a line that starts with words and ends in a price."""
    items: list[dict] = []
    words_used: list[Word] = []
    for page in ctx.content.pages:
        for line in page.lines:
            if re.match(r"\W*(?:sub\s?-?total|total|sous[- ]total|المجموع)", line.text, re.I):
                if items:
                    break
                continue
            text = " ".join(s.text for s in line.segments)
            if _NOT_AN_ITEM.search(text):
                continue
            amounts = [a for a in ctx.amounts(text) if a.has_decimals or ctx.whole_prices]
            if not amounts or amounts[-1].end < len(text.rstrip()) - 2:
                continue
            description = text[: amounts[-1].start].strip(" .-")
            if len(re.findall(r"[^\W\d_]", description)) < 3:
                continue
            quantity, unit_price = None, None
            match = _QUANTITY.match(description)
            if match:
                quantity, description = int(match["qty"]), match["rest"].strip()
            each = re.search(r"@\s*([\d.,]+)$", description)
            if each:
                unit_price = to_decimal(each.group(1), comma_decimal=ctx.comma_decimal, whole=ctx.whole_prices)
                description = description[: each.start()].strip()
            items.append(
                {
                    "description": description,
                    "quantity": quantity,
                    "unit_price": as_number(unit_price) if unit_price is not None else None,
                    "amount": as_number(amounts[-1].value),
                }
            )
            words_used += line.words
    if not items:
        return None
    evidence = "\n".join(i["description"] for i in items)
    return Candidate(items, Confidence.from_method("receipt_lines"), "receipt_lines", words_used, evidence).finish()


def items_total(candidate: Candidate | None) -> Decimal | None:
    if candidate is None or any(item.get("amount") is None for item in candidate.value):
        return None
    return sum((Decimal(str(item["amount"])) for item in candidate.value), Decimal(0))
