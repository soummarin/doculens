"""Where a scan that holds several documents might be divided. This only suggests: a person decides.

Each page after the first is asked one question: does a new document start here, or does this page continue the
one before it? Named signals speak for or against, and their points are added. The reasons are kept, like the
reasons of a confidence score.
"""

import re
from dataclasses import dataclass, field

from app.models.enums import DocumentType
from app.services.classification.rules import CUES, Classification, classify
from app.services.layout import DocumentContent, Page

THRESHOLD = 3.0
# A warning stays short. The first few places are enough to go and look.
LISTED = 3

_PAGE_OF = re.compile(r"\bpage\s*:?\s*(\d{1,3})\b|(?<![\d/.])(\d{1,3})\s*/\s*\d{1,3}\s*$", re.IGNORECASE)
_NUMBER = re.compile(
    r"(?:invoice|receipt|order|claim|check|ticket|facture|commande|sinistre|reçu|فاتورة|إيصال)"
    r"\s*(?:number|no\.?|n\s?[°º]|num[ée]ro|id|#)\s*[:#.]?\s*([A-Z0-9][A-Z0-9/-]*\d[A-Z0-9/-]*)",
    re.IGNORECASE,
)
# "Exhibit B" and "Schedule 2" belong to the document before them. "Exhibit 10.5" is a filing number on a first page.
_ATTACHMENT = re.compile(
    r"^\W*(?:exhibit|schedule|annex|appendix|attachment|annexe|ملحق)\s+(?:[A-Z]|[IVX]+|\d)\b(?![.(])", re.IGNORECASE
)
_SECTION = re.compile(r"^\W*(?:\d|article\b|section\b|clause\b|in witness\b|this\b)", re.IGNORECASE)
_NEXT_SECTION = re.compile(r"^\W*(?:(?:article|section|clause)\s+(?:\d|[IVX]+\b)|in witness whereof\b)", re.IGNORECASE)
_TITLES = [cue.pattern for cue in CUES if cue.title_bonus]
_TOTAL = re.compile(r"(?<!sub)(?<!sub )(?<!sub-)\btotal\b.*\d|(?:الإجمالي|الاجمالي|المجموع).*\d", re.IGNORECASE)
_PAID_ONCE = {DocumentType.INVOICE, DocumentType.RECEIPT, DocumentType.PURCHASE_ORDER}


@dataclass(frozen=True)
class Reason:
    code: str
    label: str
    points: float


@dataclass(frozen=True)
class SplitPoint:
    """A page where a new document seems to start."""

    page: int
    points: float
    reasons: list[Reason]


@dataclass
class _Facts:
    """What one page says about itself."""

    kind: Classification
    titles: set[str]
    numbers: set[str]
    page_number: int | None
    attachment: bool
    mid_sentence: bool
    next_section: bool
    total: bool
    shape: float


@dataclass
class _Current:
    """The document that the pages so far belong to."""

    type: DocumentType | None = None
    titles: set[str] = field(default_factory=set)
    numbers: set[str] = field(default_factory=set)
    total: bool = False
    shape: float = 0.0

    def add(self, facts: _Facts) -> None:
        if self.type is None and facts.kind.type != DocumentType.OTHER:
            self.type = facts.kind.type
        self.titles |= facts.titles
        self.numbers |= facts.numbers
        self.total = self.total or facts.total
        self.shape = facts.shape


def _titles(page: Page) -> set[str]:
    """Short headings near the top that name a type of document, such as "Invoice" or "Supply Agreement"."""
    found = set()
    for line in page.lines:
        if line.box[1] > 0.35 * page.height:
            break
        for segment in line.segments:
            text = segment.text.strip()
            large = max(word.height for word in segment.words) >= 1.18 * page.median_height
            alone = len(line.segments) == 1 and (text.isupper() or text.istitle())
            if (
                len(text.split()) <= 8
                and (large or alone)
                and not text.endswith((".", ",", ";", ":"))
                and not _SECTION.match(text)
                and any(pattern.search(text) for pattern in _TITLES)
            ):
                found.add(" ".join(text.lower().split()))
    return found


def _look_at(page: Page) -> _Facts:
    kind = classify(DocumentContent([page]))
    lines = [line.text.strip() for line in page.lines]
    edges = lines[:3] + lines[-3:]
    numbered = next((match for text in edges if (match := _PAGE_OF.search(text))), None)
    return _Facts(
        kind=kind,
        titles=_titles(page),
        numbers={match.upper() for match in _NUMBER.findall(page.text)},
        page_number=int(numbered[1] or numbered[2]) if numbered else None,
        attachment=any(_ATTACHMENT.match(text) for text in lines[:3]),
        mid_sentence=bool(lines) and lines[0][:1].islower() and len(lines[0].split()) >= 4,
        next_section=bool(lines) and bool(_NEXT_SECTION.match(lines[0])),
        total=any(_TOTAL.search(text) for text in lines),
        shape=page.width / page.height,
    )


def _reasons(facts: _Facts, current: _Current) -> list[Reason]:
    found = []
    if facts.page_number == 1:
        found.append(Reason("page_one", "It says it is page 1", 3.0))
    elif facts.page_number:
        found.append(Reason("later_page", f"It says it is page {facts.page_number}", -4.0))
    if facts.numbers and current.numbers:
        if facts.numbers & current.numbers:
            found.append(Reason("same_number", "It has the same document number as the page before", -4.0))
        else:
            found.append(Reason("new_number", "It has another document number", 3.0))
    if facts.attachment:
        found.append(Reason("attachment", "It is headed as an exhibit or schedule", -4.0))
    elif facts.titles and not (current.type == DocumentType.CONTRACT and facts.titles <= current.titles):
        # A contract repeats its own title after a table of contents or at the top of every page.
        found.append(Reason("title", "It has the title of a document at the top", 3.0))
    if facts.mid_sentence:
        found.append(Reason("mid_sentence", "It starts in the middle of a sentence", -4.0))
    if facts.next_section:
        found.append(Reason("next_section", "It starts with a later section or the signatures", -4.0))
    if current.type and facts.kind.type not in {DocumentType.OTHER, current.type}:
        found.append(Reason("other_type", "It looks like another type of document", 2.0))
    if current.total and facts.total and current.type in _PAID_ONCE:
        found.append(Reason("second_total", "The document before it already had its total", 2.0))
    if abs(facts.shape - current.shape) > 0.03:
        found.append(Reason("other_shape", "The page has another shape", 1.5))
    return found


def suggest_splits(pages: list[Page]) -> list[SplitPoint]:
    """The pages, apart from the first, where a new document seems to start."""
    points: list[SplitPoint] = []
    current = _Current()
    for index, page in enumerate(pages):
        facts = _look_at(page)
        if index:
            reasons = _reasons(facts, current)
            total = sum(reason.points for reason in reasons)
            if total >= THRESHOLD:
                points.append(SplitPoint(page.number, total, reasons))
                current = _Current()
        current.add(facts)
    return points


def split_warning(pages: list[Page]) -> dict | None:
    """What the reviewer is told. Nothing is divided, and the fields are still read from the whole file."""
    points = suggest_splits(pages)
    if not points:
        return None
    named = []
    for point in points[:LISTED]:
        why = "; ".join(reason.label[0].lower() + reason.label[1:] for reason in point.reasons if reason.points > 0)
        named.append(f"page {point.page} ({why})")
    more = f", and {len(points) - LISTED} more" if len(points) > LISTED else ""
    return {
        "code": "several_documents",
        "message": f"This file may hold several documents. A new one seems to start on {', '.join(named)}{more}. "
        "Nothing was divided. If this is right, divide the file and add each document on its own.",
    }
