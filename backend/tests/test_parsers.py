from datetime import date
from decimal import Decimal

import pytest

from app.services.extraction.parsers import find_amounts, find_currency, find_dates, find_identifier, to_decimal


@pytest.mark.parametrize(
    ("text", "comma", "expected"),
    [
        ("1,234.56", False, "1234.56"),
        ("1.234,56", True, "1234.56"),
        ("1 234,56", True, "1234.56"),
        ("1'234.50", False, "1234.50"),
        ("1,250", False, "1250"),
        ("1.250", True, "1250"),
        ("1.25", False, "1.25"),
        ("12,5", True, "12.5"),
        ("0.125", False, "0.125"),
        ("1,234,567.89", False, "1234567.89"),
        ("-42.10", False, "-42.10"),
    ],
)
def test_to_decimal_reads_regional_formats(text: str, comma: bool, expected: str) -> None:
    assert to_decimal(text, comma_decimal=comma) == Decimal(expected)


@pytest.mark.parametrize("text", ["", "abc", "12a", "--5", "."])
def test_to_decimal_rejects_non_numbers(text: str) -> None:
    assert to_decimal(text) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Total $1,571.36", ["1571.36"]),
        ("1 592,40 €", ["1592.40"]),
        ("CAD 11,701.20", ["11701.20"]),
        ("(125.00)", ["-125.00"]),
        ("-£14.50", ["-14.50"]),
        ("Sales tax (8.25%)", []),
        ("TVA 20 %", []),
        ("TVA 5,5 %", []),
        ("NS-1040", []),
        ("12/03/2026", []),
        ("10:47", []),
    ],
)
def test_find_amounts_ignores_rates_codes_and_dates(text: str, expected: list[str]) -> None:
    comma = ("," in text and "€" in text) or "TVA" in text
    assert [a.value for a in find_amounts(text, comma_decimal=comma)] == [Decimal(v) for v in expected]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("March 4, 2026", date(2026, 3, 4)),
        ("4 March 2026", date(2026, 3, 4)),
        ("2026-03-04", date(2026, 3, 4)),
        ("15/03/2026", date(2026, 3, 15)),
        ("03/27/2026", date(2026, 3, 27)),
        ("1er avril 2026", date(2026, 4, 1)),
        ("21 février 2026", date(2026, 2, 21)),
        ("18 مارس 2026", date(2026, 3, 18)),
        ("09.02.26", date(2026, 2, 9)),
        ("the 3rd of June 2026", date(2026, 6, 3)),
    ],
)
def test_find_dates_understands_many_styles(text: str, expected: date) -> None:
    assert [d.value for d in find_dates(text)] == [expected]


def test_ambiguous_dates_are_flagged_and_follow_the_convention() -> None:
    day_first, month_first = find_dates("03/04/2026", day_first=True)[0], find_dates("03/04/2026", day_first=False)[0]
    assert (day_first.value, month_first.value) == (date(2026, 4, 3), date(2026, 3, 4))
    assert day_first.ambiguous and month_first.ambiguous
    assert not find_dates("25/04/2026")[0].ambiguous
    assert not find_dates("04/04/2026")[0].ambiguous


@pytest.mark.parametrize("text", ["31/02/2026", "2026-13-01", "99/99/9999", "Ref 12-34"])
def test_impossible_dates_are_not_invented(text: str) -> None:
    assert find_dates(text) == []


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("EUR 12", "EUR"),
        ("12 €", "EUR"),
        ("£3", "GBP"),
        ("99960 DZD", "DZD"),
        ("1500 DA", "DZD"),
        ("CA$ 4", "CAD"),
        ("$5", "$"),
        ("no money", None),
    ],
)
def test_find_currency(text: str, code: str | None) -> None:
    found = find_currency(text)
    assert (found[0] if found else None) == code


def test_identifiers_need_a_digit_and_are_not_dates() -> None:
    assert find_identifier(": PO-88213")[0] == "PO-88213"
    assert find_identifier("HP 7720 1185", allow_spaces=True)[0] == "HP 7720 1185"
    assert find_identifier("Date") is None
    assert find_identifier("12/03/2026") is None
