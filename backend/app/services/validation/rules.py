"""Validation of extracted and corrected values.

Rules point a reviewer at things worth checking. Nothing here rejects a document:
the decision always belongs to a person.
"""

import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services.extraction.parsers import CURRENCIES, as_number, find_dates, rounding, to_decimal
from app.services.extraction.schema import FieldSpec, FieldType, schema_for

CENT = Decimal("0.02")


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str  # "error" needs an explicit acknowledgement before approval; "warning" does not.
    message: str
    field: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def money(value: Decimal) -> str:
    return f"{value:,.2f}"


def _decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


# ------------------------------------------------------- reviewer input


def normalize_value(spec: FieldSpec, value: Any, *, day_first: bool | None = None) -> Any:
    """Check and tidy a value typed by a reviewer. Raises ``ValueError`` with a usable message.

    ``day_first`` is the workspace's date format. It settles what 03/04/2026 means; without
    it such a date is refused.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    kind = spec.type
    if kind in {FieldType.TEXT, FieldType.MULTILINE}:
        if not isinstance(value, str):
            raise ValueError(f"{spec.label} must be text.")
        text = value.strip()
        if len(text) > (4000 if kind is FieldType.MULTILINE else 300):
            raise ValueError(f"{spec.label} is too long.")
        return text if kind is FieldType.MULTILINE else " ".join(text.split())
    if kind is FieldType.DATE:
        return _normalize_date(spec.label, value, day_first)
    if kind is FieldType.AMOUNT:
        return _normalize_amount(spec.label, value)
    if kind is FieldType.CURRENCY:
        code = str(value).strip().upper()
        if code not in CURRENCIES:
            raise ValueError(
                f"“{code[:12]}” is not a supported currency code. Use a three-letter code such as USD or EUR."
            )
        return code
    if kind is FieldType.TEXT_LIST:
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"{spec.label} must be a list of names.")
        return [" ".join(item.split())[:300] for item in value if item.strip()][:20] or None
    if kind is FieldType.LINE_ITEMS:
        return _normalize_items(value)
    if kind is FieldType.CLAUSES:
        return _normalize_records(spec.label, value, {"heading": 200, "category": 60, "text": 4000}, required="heading")
    if kind is FieldType.DATED_NOTES:
        rows = _normalize_records(spec.label, value, {"date": 10, "context": 1000}, required="date")
        for row in rows or []:
            row["date"] = _normalize_date("Date", row["date"], day_first)
        return rows
    raise ValueError(f"{spec.label} cannot be edited.")


def _normalize_date(label: str, value: Any, day_first: bool | None) -> str:
    text = str(value).strip()
    parsed = _date(text)
    if parsed is None:
        found = find_dates(text, day_first=day_first is not False)
        whole = len(found) == 1 and found[0].end - found[0].start >= len(text.rstrip("."))
        if whole and (day_first is not None or not found[0].ambiguous):
            parsed = found[0].value
    if parsed is None or not 1900 <= parsed.year <= 2100:
        raise ValueError(f"{label} is not a valid date.")
    return parsed.isoformat()


def _normalize_amount(label: str, value: Any) -> int | float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a number.")
    if isinstance(value, int | float):
        number = _decimal(value)
    else:
        # Drop a currency, and nothing else: "1e99" or "12 boxes" must not turn into a number.
        text = re.sub(rf"[$€£¥₹₺]|\b(?:{'|'.join(CURRENCIES)})\b", "", str(value)).replace("\u00a0", " ")
        number = to_decimal(text)
    if number is None or not number.is_finite():
        raise ValueError(f"{label} must be a number, for example 1250.00.")
    if abs(number) >= Decimal("1e13"):
        raise ValueError(f"{label} is too large.")
    return as_number(number)


def _normalize_items(value: Any) -> list[dict] | None:
    if not isinstance(value, list):
        raise ValueError("Line items must be a list of rows.")
    if len(value) > 500:
        raise ValueError("A document can have at most 500 line items.")
    rows = []
    for index, row in enumerate(value, start=1):
        if not isinstance(row, dict):
            raise ValueError(f"Line {index} is not valid.")
        item: dict[str, Any] = {"description": " ".join(str(row.get("description") or "").split())[:500]}
        for key, label in (("quantity", "Quantity"), ("unit_price", "Unit price"), ("amount", "Amount")):
            raw = row.get(key)
            item[key] = None if raw is None or raw == "" else _normalize_amount(f"{label} on line {index}", raw)
        if row.get("code"):
            item["code"] = " ".join(str(row["code"]).split())[:80]
        if item["description"] or any(item[k] is not None for k in ("quantity", "unit_price", "amount")):
            rows.append(item)
    return rows or None


def _normalize_records(label: str, value: Any, limits: dict[str, int], *, required: str) -> list[dict] | None:
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise ValueError(f"{label} must be a list.")
    rows = []
    for row in value[:200]:
        clean = {key: " ".join(str(row.get(key) or "").split())[:limit] for key, limit in limits.items()}
        if isinstance(row.get("page"), int):
            clean["page"] = row["page"]
        if clean[required]:
            rows.append(clean)
    return rows or None


# ---------------------------------------------------------------- rules


def validate(document_type: str, values: dict[str, Any], *, today: date | None = None) -> list[Issue]:
    schema = schema_for(document_type)
    issues: list[Issue] = []
    for spec in schema.fields:
        value = values.get(spec.name)
        if spec.required and value in (None, "", []):
            issues.append(Issue("missing_required", "error", f"{spec.label} is missing.", spec.name))
        elif spec.type is FieldType.DATE and value is not None and _date(value) is None:
            issues.append(Issue("invalid_date", "error", f"{spec.label} is not a valid date.", spec.name))
        elif spec.type is FieldType.CURRENCY and value is not None and value not in CURRENCIES:
            issues.append(Issue("invalid_currency", "error", f"{value} is not a recognised currency code.", spec.name))
        elif spec.type is FieldType.AMOUNT and value is not None:
            amount = _decimal(value)
            if amount is None:
                issues.append(Issue("invalid_amount", "error", f"{spec.label} is not a number.", spec.name))
            elif amount < 0:
                issues.append(
                    Issue(
                        "negative_amount",
                        "warning",
                        f"{spec.label} is negative. Check whether this is a credit.",
                        spec.name,
                    )
                )
    issues += _check_totals(values)
    issues += _check_items(values)
    issues += _check_dates(values, today or date.today())
    amount_name = schema.amount_field
    if amount_name and values.get(amount_name) is not None and not values.get("currency"):
        spec = schema.field("currency")
        if spec and not spec.required:
            issues.append(Issue("currency_missing", "warning", "There is an amount but no currency.", "currency"))
    return issues


def _check_totals(values: dict[str, Any]) -> Iterable[Issue]:
    subtotal, tax, total = (_decimal(values.get(k)) for k in ("subtotal", "tax_amount", "total_amount"))
    if subtotal is None or total is None:
        return
    discount = abs(_decimal(values.get("discount")) or Decimal(0))
    charges = _decimal(values.get("other_charges")) or Decimal(0)
    slack = rounding(subtotal, total, tax or Decimal(0))
    if tax is not None:
        expected = subtotal - discount + charges + tax
        # Prices that already include tax: the total is the subtotal, and tax is only stated.
        included = tax > 0 and abs(subtotal - discount + charges - total) <= slack
        # Some documents state the subtotal after the discount.
        after_discount = discount and abs(subtotal + charges + tax - total) <= slack
        if abs(expected - total) > slack and not included and not after_discount:
            parts = [f"Subtotal {money(subtotal)}"]
            parts += [f"less discount {money(discount)}"] if discount else []
            parts += [f"plus charges {money(charges)}"] if charges else []
            parts += [f"plus tax {money(tax)}"]
            hint = (
                "Check for a misread amount."
                if discount or charges
                else "Check for shipping, a discount or a misread amount."
            )
            yield Issue(
                "total_mismatch",
                "warning",
                f"{' '.join(parts)} is {money(expected)}, but the total is {money(total)}. {hint}",
                "total_amount",
            )
    elif subtotal - discount + charges > total + slack:
        yield Issue(
            "total_mismatch",
            "warning",
            f"The subtotal {money(subtotal)} is higher than the total {money(total)}.",
            "total_amount",
        )


def _check_items(values: dict[str, Any]) -> Iterable[Issue]:
    items = values.get("line_items")
    if not isinstance(items, list) or not items:
        return
    wrong = []
    for index, item in enumerate(items, start=1):
        quantity, price, amount = (_decimal(item.get(k)) for k in ("quantity", "unit_price", "amount"))
        if None not in (quantity, price, amount) and abs(quantity * price - amount) > CENT:
            wrong.append(index)
    if wrong:
        rows = ", ".join(map(str, wrong[:6]))
        noun = "Line" if len(wrong) == 1 else "Lines"
        yield Issue(
            "item_mismatch",
            "warning",
            f"{noun} {rows}: quantity times unit price does not match the amount.",
            "line_items",
        )
    amounts = [_decimal(item.get("amount")) for item in items]
    targets = [t for t in (_decimal(values.get("subtotal")), _decimal(values.get("total_amount"))) if t is not None]
    if targets and all(a is not None for a in amounts):
        summed = sum(amounts, Decimal(0))
        if all(abs(summed - target) > CENT for target in targets):
            name = "subtotal" if values.get("subtotal") is not None else "total"
            yield Issue(
                "items_sum_mismatch",
                "warning",
                f"The line items add up to {money(summed)}, but the {name} is {money(targets[0])}.",
                "line_items",
            )


_ORDERED_DATES = [
    ("invoice_date", "due_date", "The due date is before the invoice date."),
    ("issue_date", "delivery_date", "The delivery date is before the issue date."),
    ("effective_date", "end_date", "The end date is before the effective date."),
    ("incident_date", "claim_date", "The claim date is before the incident date."),
]
_PAST_DATES = {
    "invoice_date": "The invoice date is in the future.",
    "transaction_date": "The transaction date is in the future.",
    "incident_date": "The incident date is in the future.",
    "claim_date": "The claim date is in the future.",
}


def _check_dates(values: dict[str, Any], today: date) -> Iterable[Issue]:
    for first, second, message in _ORDERED_DATES:
        start, end = _date(values.get(first)), _date(values.get(second))
        if start and end and end < start:
            yield Issue("date_order", "warning", message, second)
    for name, message in _PAST_DATES.items():
        value = _date(values.get(name))
        # One day of slack for documents issued east of here.
        if value and value > today + timedelta(days=1):
            yield Issue("future_date", "warning", message, name)
