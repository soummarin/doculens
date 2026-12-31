from datetime import date

import pytest

from app.services.extraction.schema import schema_for
from app.services.validation.rules import normalize_value, validate

GOOD = {
    "invoice_number": "A-1",
    "invoice_date": "2026-03-01",
    "due_date": "2026-03-31",
    "vendor_name": "Pinegrove",
    "currency": "CAD",
    "subtotal": 100,
    "tax_amount": 13,
    "total_amount": 113,
    "line_items": [{"description": "Work", "quantity": 2, "unit_price": 50, "amount": 100}],
}
TODAY = date(2026, 4, 1)


def codes(changes: dict, kind: str = "invoice") -> set[tuple[str, str]]:
    return {(issue.code, issue.severity) for issue in validate(kind, {**GOOD, **changes}, today=TODAY)}


def test_consistent_invoice_has_no_issues() -> None:
    assert codes({}) == set()


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"invoice_number": None}, ("missing_required", "error")),
        ({"total_amount": 120}, ("total_mismatch", "warning")),
        ({"due_date": "2026-02-01"}, ("date_order", "warning")),
        ({"invoice_date": "2027-01-01", "due_date": None}, ("future_date", "warning")),
        ({"invoice_date": "2026-02-31"}, ("invalid_date", "error")),
        ({"currency": "XXX"}, ("invalid_currency", "error")),
        ({"total_amount": "abc"}, ("invalid_amount", "error")),
        ({"subtotal": -100, "tax_amount": None, "line_items": None}, ("negative_amount", "warning")),
        (
            {"line_items": [{"description": "Work", "quantity": 3, "unit_price": 50, "amount": 100}]},
            ("item_mismatch", "warning"),
        ),
        (
            {"line_items": [{"description": "Work", "quantity": 1, "unit_price": 70, "amount": 70}]},
            ("items_sum_mismatch", "warning"),
        ),
    ],
)
def test_each_rule(changes: dict, expected: tuple[str, str]) -> None:
    assert expected in codes(changes)


def test_one_cent_of_rounding_is_accepted() -> None:
    assert codes({"tax_amount": 13.01}) == set()


def test_unusual_amounts_are_not_flagged_for_being_unusual() -> None:
    assert codes({"subtotal": 9_000_000, "tax_amount": 0, "total_amount": 9_000_000, "line_items": None}) == set()


def test_amount_without_currency_is_a_warning_when_currency_is_optional() -> None:
    issues = validate(
        "contract",
        {"contract_title": "T", "parties": ["A", "B"], "effective_date": "2026-01-01", "contract_value": 5},
        today=TODAY,
    )
    assert [(i.code, i.severity) for i in issues] == [("currency_missing", "warning")]


@pytest.mark.parametrize(
    ("name", "typed", "stored"),
    [
        ("total_amount", "1,250.50", 1250.5),
        ("total_amount", "€ 1 250,50", 1250.5),
        ("total_amount", 7, 7),
        ("invoice_date", "2026-03-04", "2026-03-04"),
        ("invoice_date", "4 March 2026", "2026-03-04"),
        ("currency", " eur ", "EUR"),
        ("vendor_name", "  Pine \n grove ", "Pine grove"),
        ("vendor_name", "   ", None),
        ("vendor_address", " 1 Road\nTown ", "1 Road\nTown"),
    ],
)
def test_reviewer_input_is_normalised(name: str, typed: object, stored: object) -> None:
    assert normalize_value(schema_for("invoice").field(name), typed) == stored


@pytest.mark.parametrize(
    ("name", "typed"),
    [
        ("total_amount", "lots"),
        ("total_amount", True),
        ("total_amount", "1e99"),
        ("invoice_date", "2026-02-30"),
        ("invoice_date", "03/04/2026"),
        ("currency", "DOLLARS"),
        ("vendor_name", ["x"]),
        ("vendor_name", "x" * 301),
        ("line_items", "x"),
        ("line_items", [{"description": "a", "amount": "x"}]),
    ],
)
def test_bad_reviewer_input_is_refused(name: str, typed: object) -> None:
    with pytest.raises(ValueError):
        normalize_value(schema_for("invoice").field(name), typed)


@pytest.mark.parametrize(("day_first", "stored"), [(True, "2026-04-03"), (False, "2026-03-04")])
def test_typed_date_follows_the_workspace_format(day_first: bool, stored: str) -> None:
    spec = schema_for("invoice").field("invoice_date")
    assert normalize_value(spec, "03/04/2026", day_first=day_first) == stored
    assert normalize_value(spec, "2026-04-03", day_first=day_first) == "2026-04-03"
    with pytest.raises(ValueError, match="not a valid date"):
        normalize_value(spec, "due 3 April 2026 or so", day_first=day_first)
