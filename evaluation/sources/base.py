"""What every dataset module provides."""

import hashlib
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from evaluation.truth import Truth


@dataclass(frozen=True)
class Source:
    name: str
    title: str
    category: str
    licence: str
    licence_url: str
    home: str
    # Chooses the files. Runs once, and its answer is kept in the manifest.
    select: Callable[[], list[dict]]
    # Downloads the given manifest entries and yields (entry, file bytes or None, label data).
    download: Callable[[list[dict]], Iterable[tuple[dict, bytes | None, object]]]
    # Turns one download into the common format.
    convert: Callable[[dict, object], Truth | None]
    citation: str = ""
    notes: str = ""
    redistributable: bool = True
    # "ocr" sources have text to compare. "fields" sources have values to compare.
    measures: tuple[str, ...] = field(default=("classification", "fields"))


def pick(names: Iterable[str], count: int, seed: str) -> list[str]:
    """The same pseudo-random choice on every computer, without depending on a random generator."""
    return sorted(names, key=lambda name: hashlib.sha256(f"{seed}:{name}".encode()).hexdigest())[:count]


def slash_date(text: str, order: str) -> str | None:
    """Read 5/8/14 or 02.09.2021 with a known order ("dmy" or "mdy")."""
    match = re.search(r"(?<!\d)(\d{1,2})\s?[/.\-]\s?(\d{1,2})\s?[/.\-]\s?(\d{4}|\d{2})(?!\d)", text)
    if not match:
        return None
    first, second, year = (int(part) for part in match.groups())
    year += (2000 if year < 70 else 1900) if year < 100 else 0
    day, month = (first, second) if order == "dmy" else (second, first)
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def decimal(text: str) -> Decimal | None:
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def unit_box(x0: float, y0: float, x1: float, y1: float, width: float, height: float, page: int = 1) -> dict:
    return {
        "page": page,
        "x": round(min(x0, x1) / width, 5),
        "y": round(min(y0, y1) / height, 5),
        "w": round(abs(x1 - x0) / width, 5),
        "h": round(abs(y1 - y0) / height, 5),
    }
