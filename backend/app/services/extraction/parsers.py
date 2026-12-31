"""Typed parsing of amounts, dates, currencies and identifiers.

Every parser returns ``None`` rather than guessing when the text does not hold a
value of its type.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

# ISO 4217 codes accepted by validation and offered in the interface.
CURRENCIES: dict[str, str] = {
    "USD": "US dollar",
    "EUR": "Euro",
    "GBP": "Pound sterling",
    "CAD": "Canadian dollar",
    "AUD": "Australian dollar",
    "NZD": "New Zealand dollar",
    "CHF": "Swiss franc",
    "JPY": "Japanese yen",
    "CNY": "Chinese yuan",
    "INR": "Indian rupee",
    "IDR": "Indonesian rupiah",
    "SEK": "Swedish krona",
    "NOK": "Norwegian krone",
    "DKK": "Danish krone",
    "PLN": "Polish zloty",
    "CZK": "Czech koruna",
    "HUF": "Hungarian forint",
    "RON": "Romanian leu",
    "TRY": "Turkish lira",
    "ZAR": "South African rand",
    "BRL": "Brazilian real",
    "MXN": "Mexican peso",
    "SGD": "Singapore dollar",
    "HKD": "Hong Kong dollar",
    "DZD": "Algerian dinar",
    "MAD": "Moroccan dirham",
    "TND": "Tunisian dinar",
    "EGP": "Egyptian pound",
    "SAR": "Saudi riyal",
    "AED": "UAE dirham",
    "QAR": "Qatari riyal",
    "KWD": "Kuwaiti dinar",
    "BHD": "Bahraini dinar",
    "JOD": "Jordanian dinar",
    "LBP": "Lebanese pound",
    "XOF": "West African CFA franc",
    "XAF": "Central African CFA franc",
}

DOLLAR_CURRENCIES = {"USD", "CAD", "AUD", "NZD", "SGD", "HKD"}

_CURRENCY_MARKS: list[tuple[str, str]] = [
    (r"US\$", "USD"),
    (r"CA\$|C\$|CDN\$", "CAD"),
    (r"AU\$|A\$", "AUD"),
    (r"NZ\$", "NZD"),
    (r"S\$", "SGD"),
    (r"HK\$", "HKD"),
    (r"€", "EUR"),
    (r"(?<!E)£(?!E)", "GBP"),
    (r"₹", "INR"),
    (r"(?<![A-Za-z])Rp(?![A-Za-z])", "IDR"),
    (r"(?<![A-Za-z.])L\.?\s?E(?![A-Za-z])|E£|£E|جنيه(?: مصري)?|ج\.\s?م", "EGP"),
    (r"¥", "JPY"),
    (r"₺", "TRY"),
    (r"zł", "PLN"),
    (r"R\$", "BRL"),
    (r"د\.?\s?ج\.?", "DZD"),
    (r"(?<![A-Za-z])DA(?![A-Za-z])", "DZD"),
    (r"د\.?\s?م\.?", "MAD"),
    (r"ر\.?\s?س\.?", "SAR"),
    (r"د\.?\s?إ\.?", "AED"),
    (r"دينار جزائري", "DZD"),
    (r"درهم مغربي", "MAD"),
    (r"ريال سعودي", "SAR"),
    (r"يورو", "EUR"),
    (r"(?i:\beuros?\b)", "EUR"),
    (r"(?i:\bpounds sterling\b)", "GBP"),
    (r"(?i:\bdinars? algériens?\b)", "DZD"),
]
_ISO_CODE = re.compile(rf"(?<![A-Za-z])({'|'.join(CURRENCIES)})(?![A-Za-z])")

_NUMBER = r"\d{1,3}(?:(?:[ '.,]|[.,] )\d{3})+(?:[.,]\d{1,3})?|\d+(?:[.,]\d{1,3})?"
_MONEY_MARK = r"Rp\.?(?=\s?\d)|L\.?E\.?(?=\s?\d)|E£|£E|US\$|CA\$|CDN\$|C\$|AU\$|A\$|NZ\$|HK\$|S\$|R\$|[$€£¥₹₺]|[A-Z]{3}(?=[ \d])|DA\b"
AMOUNT = re.compile(
    rf"(?P<neg>[-−(]\s*)?(?P<pre>{_MONEY_MARK})?\s*(?P<neg2>[-−]\s*)?(?P<num>{_NUMBER})(?![\d%])(?!\s?%)(?![.,]\d)"
    rf"\s*(?P<post>L\.?E\b|E£|[$€£¥₹₺]|zł|[A-Z]{{3}}\b|DA\b|د\.?\s?ج\.?)?(?P<close>\s*\))?"
)


@dataclass(frozen=True)
class ParsedAmount:
    value: Decimal
    start: int
    end: int
    has_currency: bool
    has_decimals: bool


@dataclass(frozen=True)
class ParsedDate:
    value: date
    start: int
    end: int
    ambiguous: bool


def to_decimal(raw: str, *, comma_decimal: bool = False, whole: bool = False) -> Decimal | None:
    """Read a number written in English, French, German or Swiss style.

    ``whole`` says that the document writes prices without decimals, so "45.500" and "45,500" are both 45500.
    """
    text = raw.strip().replace(" ", "").replace("'", "")
    if not re.fullmatch(r"-?\d[\d.,]*", text):
        return None
    last_dot, last_comma = text.rfind("."), text.rfind(",")
    if last_dot >= 0 and last_comma >= 0:
        decimal_mark = "." if last_dot > last_comma else ","
        text = text.replace("," if decimal_mark == "." else ".", "").replace(decimal_mark, ".")
    elif last_dot >= 0 or last_comma >= 0:
        mark = "." if last_dot >= 0 else ","
        head, _, tail = text.rpartition(mark)
        grouped = mark in head or (len(tail) == 3 and len(head.lstrip("-")) <= 3 and head.lstrip("-") != "0")
        # "1.250" is 1250 where commas mark decimals and 1.25 elsewhere; "1,250" is the reverse.
        if grouped and mark not in head:
            grouped = whole or (mark == ",") != comma_decimal
        text = text.replace(mark, "") if grouped else text.replace(mark, ".")
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def find_amounts(text: str, *, comma_decimal: bool = False, whole: bool = False) -> list[ParsedAmount]:
    found = []
    for match in AMOUNT.finditer(text):
        # A number glued to letters ("NS-1040", "M10") is a code, not an amount.
        before = text[match.start("num") - 1] if match.start("num") > 0 else " "
        after = text[match.end("num")] if match.end("num") < len(text) else " "
        if before.isalpha() and not match.group("pre"):
            continue
        # The same goes for a hyphenated code, and for the minutes in "10:47".
        joined = text[: match.start("num")].rstrip("-−")[-1:] if before in "-−" else ""
        if joined.isalnum() or (before == ":" and text[: match.start("num") - 1][-1:].isdigit()):
            continue
        if (
            before in "/#"
            or after in "/:"
            or (after.isalpha() and not match.group("post"))
            or (after == "-" and text[match.end("num") + 1 : match.end("num") + 2].isalnum())
        ):
            continue
        prefix_code = match.group("pre")
        if (
            prefix_code
            and prefix_code.isalpha()
            and prefix_code not in CURRENCIES
            and prefix_code not in {"DA", "Rp", "LE"}
        ):
            prefix_code = None
        suffix_code = match.group("post")
        if (
            suffix_code
            and suffix_code.isascii()
            and suffix_code.isalpha()
            and suffix_code not in CURRENCIES
            and suffix_code not in {"DA", "LE"}
        ):
            suffix_code = None
        value = to_decimal(match.group("num"), comma_decimal=comma_decimal, whole=whole)
        if value is None:
            continue
        negative = bool(match.group("neg2")) or bool(
            match.group("neg") and ("(" not in match.group("neg") or match.group("close"))
        )
        start = match.start("pre") if prefix_code else match.start("num")
        end = match.end("post") if suffix_code else match.end("num")
        found.append(
            ParsedAmount(
                -value if negative else value,
                start,
                end,
                bool(prefix_code or suffix_code),
                bool(re.search(r"[.,]\d{2}$", match.group("num"))),
            )
        )
    return found


def find_currency(text: str) -> tuple[str, int, int] | None:
    """Return an explicit currency. A bare "$" is reported as "$": it names several currencies."""
    match = _ISO_CODE.search(text)
    if match:
        return match.group(1), match.start(), match.end()
    for pattern, code in _CURRENCY_MARKS:
        match = re.search(pattern, text)
        if match:
            return code, match.start(), match.end()
    position = text.find("$")
    return ("$", position, position + 1) if position >= 0 else None


_MONTHS: dict[str, int] = {}
for _number, _names in enumerate(
    [
        "january jan janvier janv يناير جانفي كانون_الثاني",
        "february feb février fevrier févr fevr فبراير فيفري شباط",
        "march mar mars مارس آذار",
        "april apr avril avr أبريل ابريل أفريل نيسان",
        "may mai مايو ماي أيار",
        "june jun juin يونيو جوان حزيران",
        "july jul juillet juil يوليو جويلية تموز",
        "august aug août aout أغسطس اغسطس أوت آب",
        "september sep sept septembre سبتمبر أيلول",
        "october oct octobre أكتوبر اكتوبر تشرين_الأول",
        "november nov novembre نوفمبر تشرين_الثاني",
        "december dec décembre decembre déc ديسمبر كانون_الأول",
    ],
    start=1,
):
    for _name in _names.split():
        _MONTHS[_name.replace("_", " ")] = _number

_MONTH_NAMES = "|".join(sorted(map(re.escape, _MONTHS), key=len, reverse=True))
_DATE_PATTERNS = [
    ("ymd", re.compile(r"(?<![\d/.-])(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?![\d/])")),
    (
        "dmy_name",
        re.compile(
            rf"(?<!\d)(\d{{1,2}})(?:\s?(?:st|nd|rd|th|er)\b|\.)?(?:\s+(?:day\s+)?of)?[\s-]+({_MONTH_NAMES})\.?,?[\s-]+(\d{{4}})(?!\d)",
            re.I,
        ),
    ),
    (
        "mdy_name",
        re.compile(rf"(?<!\w)({_MONTH_NAMES})\.?\s+(\d{{1,2}})(?:\s?(?:st|nd|rd|th)\b)?,?\s+(\d{{4}})(?!\d)", re.I),
    ),
    ("numeric", re.compile(r"(?<![\d/.-])(\d{1,2})\s?([/.-])\s?(\d{1,2})\s?\2\s?(\d{4}|\d{2})(?![\d/])")),
]


def find_dates(text: str, *, day_first: bool = True) -> list[ParsedDate]:
    """Find calendar dates. ``ambiguous`` marks 03/04/2026-style dates that need a convention."""
    found: list[ParsedDate] = []
    for kind, pattern in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            if any(match.start() < other.end and other.start < match.end() for other in found):
                continue
            ambiguous = False
            if kind == "ymd":
                year, month, day = (int(g) for g in match.groups())
            elif kind == "dmy_name":
                day, month, year = int(match[1]), _MONTHS[match[2].lower()], int(match[3])
            elif kind == "mdy_name":
                month, day, year = _MONTHS[match[1].lower()], int(match[2]), int(match[3])
            else:
                first, second, year = int(match[1]), int(match[3]), int(match[4])
                year = year + (2000 if year < 70 else 1900) if year < 100 else year
                if first > 12 >= second:
                    day, month = first, second
                elif second > 12 >= first:
                    month, day = first, second
                else:
                    # Dates with dots are written day first everywhere they are customary.
                    day, month = (first, second) if day_first or match[2] == "." else (second, first)
                    ambiguous = first != second
            try:
                value = date(year, month, day)
            except ValueError:
                continue
            if 1950 <= year <= 2100:
                found.append(ParsedDate(value, match.start(), match.end(), ambiguous))
    return sorted(found, key=lambda d: d.start)


_IDENTIFIER = re.compile(r"[A-Z0-9](?:[A-Z0-9]|[-/._](?=[A-Z0-9]))*", re.I)


def find_identifier(text: str, *, allow_spaces: bool = False, minimum: int = 2) -> tuple[str, int, int] | None:
    """Read a reference such as ``PO-88213``. It must contain a digit, and must not be a date."""
    offset = len(text) - len(text.lstrip(" :#.-–°º"))
    if allow_spaces:
        match = re.compile(r"[A-Z0-9][A-Z0-9 ./-]*[A-Z0-9]", re.I).match(text, offset)
        if match and any(ch.isdigit() for ch in match.group()):
            # Stop at a double gap or at a following lowercase word.
            value = re.split(r"\s{2,}|\s(?=[A-Za-z]*[a-z])", match.group())[0].strip()
            if len(value) >= minimum and any(ch.isdigit() for ch in value):
                return value, match.start(), match.start() + len(value)
        return None
    match = _IDENTIFIER.match(text, offset)
    if not match:
        return None
    value = match.group()
    if len(value) < minimum or not any(ch.isdigit() for ch in value):
        return None
    if any(d.start <= match.start() < d.end for d in find_dates(text)):
        return None
    return value, match.start(), match.end()


def as_number(value: Decimal) -> int | float:
    """JSON-friendly number that keeps cents exact at document scale."""
    return int(value) if value == value.to_integral_value() else float(value)


def rounding(*values: Decimal) -> Decimal:
    """How far a sum may be off. Prices without cents are rounded to whole units before they are added."""
    whole = all(value == value.to_integral_value() for value in values)
    return Decimal(1) if whole and max(abs(value) for value in values) >= 1000 else Decimal("0.02")
