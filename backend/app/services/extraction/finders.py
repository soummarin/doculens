"""Building blocks for the document-specific extractors.

The central idea: a business document says what a value is with a *label*, and
puts the value on the same line, in the next cell, or in the cell below.
``find_labelled`` searches those three places and records which one matched.
"""

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.services.extraction import confidence as c
from app.services.extraction.confidence import Confidence
from app.services.extraction.parsers import (
    DOLLAR_CURRENCIES,
    ParsedAmount,
    find_amounts,
    find_currency,
    find_dates,
    find_identifier,
    rounding,
)
from app.services.layout import DocumentContent, Line, Page, Segment, Word, evidence_boxes

# ---------------------------------------------------------------- candidates


@dataclass
class Candidate:
    """A possible value with everything needed to defend it."""

    value: Any
    confidence: Confidence
    method: str
    words: list[Word]
    evidence: str
    label_words: list[Word] = field(default_factory=list)

    @property
    def score(self) -> float:
        return self.confidence.score

    @property
    def page(self) -> int | None:
        return self.words[0].page if self.words else None

    def boxes(self, content: DocumentContent) -> list[dict]:
        return evidence_boxes(self.label_words, content, "label") + evidence_boxes(self.words, content)

    def finish(self) -> "Candidate":
        self.confidence.apply_ocr([w.confidence for w in self.words if w.confidence is not None])
        return self


# Currencies with three decimals: "1.250" is one and a quarter dinars.
_THREE_DECIMALS = re.compile(r"\b(?:KWD|BHD|TND|JOD|OMR|LYD|IQD|KD|BD|DT|RO)\b|[\u0600-\u06ff]")


def _prices_are_whole(text: str) -> bool:
    """True where "45.500" or "45,500" means forty-five thousand five hundred.

    Only asked when no price on the document has two decimals.
    """
    grouped = re.findall(r"(?<![\d.,])[1-9]\d{0,2}(?:[.,]\d{3})+(?![\d.,])", text)
    below_one = re.search(r"(?<![\d.,])0[.,]\d{3}(?!\d)", text)
    # Only dinars and rials have prices with three decimals.
    return bool(grouped) and not below_one and not _THREE_DECIMALS.search(text)


@dataclass
class Context:
    """Document-wide facts every extractor needs, worked out once."""

    content: DocumentContent
    language: str | None = None
    preferred_currency: str = "USD"
    prefer_day_first: bool = True
    comma_decimal: bool = field(init=False)
    whole_prices: bool = field(init=False)
    many_whole_prices: bool = field(init=False)
    day_first: bool = field(init=False)
    date_order_known: bool = field(init=False)

    def __post_init__(self) -> None:
        text = self.content.text
        comma = len(re.findall(r"\d,\d{2}(?!\d)", text))
        dot = len(re.findall(r"\d\.\d{2}(?!\d)", text))
        self.whole_prices = not comma and not dot and _prices_are_whole(text)
        self.many_whole_prices = len(re.findall(r"(?<![\d.,])[1-9]\d{0,2}[.,]\d{3}(?![\d])", text)) >= 3
        self.comma_decimal = comma > dot if comma != dot else self.language == "fr"
        self._infer_date_order(text)

    def amounts(self, text: str) -> list[ParsedAmount]:
        return find_amounts(text, comma_decimal=self.comma_decimal, whole=self.whole_prices)

    def _infer_date_order(self, text: str) -> None:
        votes = {True: 0, False: 0}
        for first, second in re.findall(r"(?<![\d/.-])(\d{1,2})[/.-](\d{1,2})[/.-](?:\d{4}|\d{2})(?!\d)", text):
            if int(first) > 12 >= int(second):
                votes[True] += 1
            elif int(second) > 12 >= int(first):
                votes[False] += 1
        if votes[True] != votes[False]:
            # Another date on the same document settles the order.
            self.day_first, self.date_order_known = votes[True] > votes[False], True
        elif self.language in {"fr", "ar"}:
            self.day_first, self.date_order_known = True, True
        else:
            self.day_first, self.date_order_known = self.prefer_day_first, False


# -------------------------------------------------------------------- labels


@dataclass(frozen=True)
class Label:
    pattern: re.Pattern[str]
    strength: str  # "specific", "normal" or "generic"
    # Everyday words such as "to" are a label only when they stand alone or before a colon.
    needs_colon: bool = False


_KNOWN_LABELS: list[re.Pattern[str]] = []
_SEPARATOR = r"(?:\s*(?:[:#№=]|n°|nº|no\b\.?|(?<=\s)[-–]))*\s*"


# Spelling variants, and letters that differ only by dots OCR easily misses. Used for
# matching labels, never for values. One character maps to one, so offsets stay valid.
_ARABIC_FOLD = str.maketrans("أإآىةغجخذزضظشثق", "ااايهعححدرصطستف")


def fold(text: str) -> str:
    # Some programs print "SUB_TOTAL" and "BILL_TO".
    return text.replace("_", " ").translate(_ARABIC_FOLD)


def _compile(source: str) -> re.Pattern[str]:
    # \b does not work after Arabic marks or symbols, so use explicit letter checks.
    return re.compile(rf"(?<![^\W\d_])(?:{fold(source)})(?![^\W\d_])", re.IGNORECASE)


# "Date" as the whole label. "Date d'échéance", "Date of delivery" and "Date due" name another date. The
# longer labels that do mean the date of the document are listed by each type and are tried first.
PLAIN_DATE = r"date(?!\s*(?:d['’]|(?:de|du|des|due|of|limite|required)\b))"


def labels(
    *,
    specific: Sequence[str] = (),
    normal: Sequence[str] = (),
    generic: Sequence[str] = (),
    alone: Sequence[str] = (),
) -> list[Label]:
    built = [
        Label(_compile(source), strength)
        for strength, group in (("specific", specific), ("normal", normal), ("generic", generic))
        for source in group
    ]
    built += [Label(_compile(source), "normal", needs_colon=True) for source in alone]
    _KNOWN_LABELS.extend(label.pattern for label in built)
    return built


labels(
    normal=[
        r"tel(?:ephone)?|phone|fax|mobile|e-?mail|website|web|url",
        r"téléphone|télécopie|courriel|site web",
        r"هاتف|الهاتف|فاكس|البريد الإلكتروني",
        r"page|notes?|remarks|remarques|ship to|livré à|deliver to|bank details|iban|bic|swift",
        r"siret|siren|rcs|ape|vat (?:no|number)|registration (?:no|number)|gstin(?: no\.?)?",
        r"address|adresse|العنوان|total in words|amount in words|bank name|branch name|account (?:no\.?|number|name)",
        r"adresse de livraison|delivery address|delivered to",
    ]
)


def is_label(text: str) -> bool:
    """True when a piece of text is itself a field label rather than a value."""
    stripped = fold(text.strip(" :#.-–"))
    if not stripped or len(stripped) > 45:
        return not stripped
    if text.rstrip().endswith(":") and not any(ch.isdigit() for ch in text):
        return True
    for pattern in _KNOWN_LABELS:
        match = pattern.match(stripped)
        if match and len(stripped) - match.end() <= 4:
            return True
    return False


def opens_with_label(text: str) -> bool:
    """True for a run such as "Total due: 410.00", which starts a new field."""
    folded = fold(text.strip())
    return is_label(text) or any(
        (match := pattern.match(folded)) and folded[match.end() :].lstrip().startswith(":") for pattern in _KNOWN_LABELS
    )


@dataclass
class LabelHit:
    line: Line
    segment: Segment
    position: int
    start: int
    end: int
    strength: str

    @property
    def words(self) -> list[Word]:
        return self.segment.span.words_between(self.start, self.end)


def find_label_hits(content: DocumentContent, wanted: Iterable[Label]) -> list[LabelHit]:
    hits: list[LabelHit] = []
    wanted = list(wanted)
    for line in content.lines:
        for position, segment in enumerate(line.segments):
            folded = fold(segment.text)
            for label in wanted:
                match = label.pattern.search(folded)
                if not match:
                    continue
                at_start = match.start() <= 2
                # A label in the middle of a run counts only when a colon confirms it.
                if not at_start and not re.match(r"\s*(?:n°|no\.?|#)?\s*:", segment.text[match.end() :]):
                    continue
                # "Due date:" is not a "Date:", and "Related invoice:" is not this invoice.
                # Only for Latin text: Arabic writes the whole noun phrase in front of its adjective.
                if not at_start and re.search(r"[a-zà-ÿ]{2,}['’\s-]$", folded[: match.start()], re.IGNORECASE):
                    continue
                if label.needs_colon and re.match(r"\s*[^\s:]", segment.text[match.end() :]):
                    continue
                tail = re.compile(_SEPARATOR, re.IGNORECASE).match(segment.text, match.end())
                hits.append(
                    LabelHit(
                        line, segment, position, match.start(), tail.end() if tail else match.end(), label.strength
                    )
                )
                break
    return hits


# --------------------------------------------------------------- typed values

Parsed = tuple[Any, int, int, list[tuple[str, str, float]]]
Parser = Callable[[str], Parsed | None]


def date_parser(ctx: Context) -> Parser:
    def parse(text: str) -> Parsed | None:
        found = find_dates(text, day_first=ctx.day_first)
        if not found:
            return None
        first = found[0]
        notes = [c.VALID_FORMAT]
        if first.ambiguous and not ctx.date_order_known:
            notes.append(c.AMBIGUOUS_DATE)
        return first.value.isoformat(), first.start, first.end, notes

    return parse


_DOTTED = re.compile(r"\d\.\d{3}(?!\d)")


def amount_parser(ctx: Context) -> Parser:
    def parse(text: str) -> Parsed | None:
        found = ctx.amounts(text)
        if not found:
            return None
        # "Subtotal (4 items) 45.00": prefer what is written like money, and the last one.
        money = [a for a in found if a.has_currency or a.has_decimals]
        chosen = (money or found)[-1]
        notes = [c.VALID_FORMAT] if money else []
        if ctx.whole_prices and _DOTTED.search(text[chosen.start : chosen.end]):
            notes.append(c.DOTS_GROUP if ctx.many_whole_prices else c.DOTS_GROUP_WEAK)
        return chosen.value, chosen.start, chosen.end, notes

    return parse


def identifier_parser(*, allow_spaces: bool = False, minimum: int = 2) -> Parser:
    def parse(text: str) -> Parsed | None:
        found = find_identifier(text, allow_spaces=allow_spaces, minimum=minimum)
        return (*found, [c.VALID_FORMAT]) if found else None

    return parse


def text_parser(*, maximum: int = 120, pattern: re.Pattern[str] | None = None) -> Parser:
    def parse(text: str) -> Parsed | None:
        stripped = text.strip(" :-–")
        if len(stripped) < 2 or len(stripped) > maximum or is_label(stripped) or not re.search(r"[^\W\d_]", stripped):
            return None
        if pattern and not pattern.search(stripped):
            return None
        start = text.index(stripped)
        # Stop where another "Label:" begins on the same run.
        following = re.search(r"\s{2,}|\s(?=[^\W\d_]{2,14}(?:\s[^\W\d_]{2,14})?\s?:)", stripped)
        if following and following.start() >= 2:
            stripped = stripped[: following.start()].rstrip()
        return stripped, start, start + len(stripped), []

    return parse


# --------------------------------------------------------------------- search


def _neighbours(hit: LabelHit) -> list[Segment]:
    segments = hit.line.segments
    before, after = segments[: hit.position][::-1], segments[hit.position + 1 :]
    # Arabic labels have their value on the left, unless the app that made the page kept an English layout.
    return (before or after) if hit.segment.rtl else after


def _aligned(segment: Segment, reference: Segment, page_width: float) -> bool:
    tolerance = 0.015 * page_width
    ax0, _, ax1, _ = reference.box
    bx0, _, bx1, _ = segment.box
    return min(ax1, bx1) - max(ax0, bx0) > 0 or abs(ax0 - bx0) < tolerance or abs(ax1 - bx1) < tolerance


def _below(content: DocumentContent, hit: LabelHit, depth: int) -> Iterable[Segment]:
    page = content.page(hit.line.page)
    bottom = hit.segment.box[3]
    unit = max(hit.line.height, page.median_height)
    for line in page.lines[hit.line.index + 1 : hit.line.index + 1 + depth + 2]:
        for segment in line.segments:
            if _aligned(segment, hit.segment, page.width):
                if segment.box[1] - bottom > 1.9 * unit:
                    return
                yield segment
                depth -= 1
                bottom = segment.box[3]
                break
        if depth <= 0:
            return


def find_labelled(
    ctx: Context,
    wanted: list[Label],
    parse: Parser,
    *,
    below: int = 1,
    beside: int = 2,
    finish: bool = True,
) -> list[Candidate]:
    """Every value found next to one of the labels, best first."""
    found: list[Candidate] = []
    for hit in find_label_hits(ctx.content, wanted):
        candidate = (
            _try_inline(hit, parse)
            or _try_segments(hit, _neighbours(hit)[:beside], parse, "label_beside")
            or _try_segments(hit, _below(ctx.content, hit, below), parse, "label_below")
        )
        if candidate is None:
            continue
        if hit.strength == "specific":
            candidate.confidence.add(*c.SPECIFIC_LABEL)
        elif hit.strength == "generic":
            candidate.confidence.add(*c.GENERIC_LABEL)
        found.append(candidate)
    found.sort(key=lambda item: item.confidence.raw, reverse=True)
    if found:
        note_agreement(ctx, found)
    return [item.finish() for item in found] if finish else found


def _try_inline(hit: LabelHit, parse: Parser) -> Candidate | None:
    remainder = hit.segment.text[hit.end :]
    parsed = parse(remainder) if remainder.strip() else None
    if parsed is None:
        return None
    value, start, end, notes = parsed
    words = hit.segment.span.words_between(hit.end + start, hit.end + end)
    return _candidate(value, "label_inline", notes, words, hit, hit.segment.text)


def _try_segments(hit: LabelHit, segments: Iterable[Segment], parse: Parser, method: str) -> Candidate | None:
    for segment in segments:
        if is_label(segment.text):
            return None
        parsed = parse(segment.text)
        if parsed is None:
            continue
        value, start, end, notes = parsed
        if method == "label_below" and end - start < 0.25 * len(segment.text) and len(segment.text.split()) > 6:
            return None  # A sentence that happens to mention an amount or a date.
        glue = "\n" if method == "label_below" else "   "
        return _candidate(
            value, method, notes, segment.span.words_between(start, end), hit, f"{hit.segment.text}{glue}{segment.text}"
        )
    return None


def _candidate(value, method, notes, words, hit: LabelHit, evidence: str) -> Candidate:
    confidence = Confidence.from_method(method)
    for note in notes:
        confidence.add(*note)
    return Candidate(value, confidence, method, words, evidence, hit.words)


def note_agreement(ctx: Context, found: list[Candidate]) -> None:
    """Record whether other matches of the same label back up or contradict the best one."""
    best = found[0]
    rivals = [other for other in found[1:] if other.confidence.raw >= best.confidence.raw - 0.05]
    if any(other.value != best.value for other in rivals):
        best.confidence.add(*c.COMPETING)
    elif isinstance(best.value, str) and len(best.value) >= 4:
        visible = " ".join(w.text for w in best.words)
        if visible and ctx.content.flow.text.count(visible) > 1:
            best.confidence.add(*c.REPEATED)


def best(candidates: list[Candidate]) -> Candidate | None:
    return max(candidates, key=lambda item: item.score, default=None)


def from_flow(
    ctx: Context, start: int, end: int, value: Any, method: str, notes=(), *, evidence: str | None = None
) -> Candidate:
    """Build a candidate from a character range of the running text."""
    confidence = Confidence.from_method(method)
    for note in notes:
        confidence.add(*note)
    words = ctx.content.flow.words_between(start, end)
    return Candidate(value, confidence, method, words, evidence or sentence_around(ctx, start, end)).finish()


_SENTENCE_START = re.compile(r"(?<=[.;:!?؟])\s+(?=[A-ZÀ-Ý\u0600-\u06ff])|\n\n")
_SENTENCE_END = re.compile(r"[.;!?؟](?=\s|$)|\n\n")


def sentence_bounds(text: str, start: int, end: int, limit: int = 420) -> tuple[int, int]:
    """The sentence containing a range, bounded by punctuation or by a paragraph break."""
    floor = max(0, start - limit)
    starts = [m.end() for m in _SENTENCE_START.finditer(text, floor, start + 1) if m.end() <= start]
    left = starts[-1] if starts else (0 if floor == 0 else max(floor, start - 120))
    stop = _SENTENCE_END.search(text, end, min(len(text), end + limit))
    right = stop.start() + (0 if stop.group().startswith("\n") else 1) if stop else min(len(text), end + 120)
    return left, right


def sentence_around(ctx: Context, start: int, end: int, limit: int = 420) -> str:
    left, right = sentence_bounds(ctx.content.flow.text, start, end, limit)
    return " ".join(ctx.content.flow.text[left:right].split())


# -------------------------------------------------------------------- parties

COMPANY = re.compile(
    r"(?<![^\W\d_])(?:l\.?l\.?c|l\.?l\.?p|ltd|limited|inc|incorporated|corp|corporation|co|company|plc|gmbh|ag|s\.?a\.?r\.?l|"
    r"s\.?a\.?s|s\.?a|eurl|spa|snc|s\.?r\.?l|bv|nv|ab|oy|trust|society|group|studio|partners|associates|& (?:sons|co|fils)|"
    r"شركة|مؤسسة|مجموعة)(?![^\W\d_])\.?",
    re.IGNORECASE,
)
_CONTACT = re.compile(
    r"@|www\.|https?:|(?:^|\s)(?:tel|phone|fax|tél|téléphone|mobile|e-?mail|هاتف)\b|"
    r"\b(?:tax id|vat|tva|siret|siren|ein|nif|rcs|ice)\b|الرقم الضريبي",
    re.IGNORECASE,
)
_DOCUMENT_TITLES = re.compile(
    r"^\W*(?:tax |sales |commercial |pro ?forma |final )?(?:invoices?|receipts?|purchase orders?|orders?|statement|bill|credit note|"
    r"facture|reçu|ticket|bon de commande|commande|devis|contrat|contract|agreement|claim form|فاتورة|إيصال|أمر شراء|عقد)\b.{0,16}$",
    re.IGNORECASE,
)


def collect_block(
    ctx: Context, page_number: int, after_line: int, anchor: Segment, *, limit: int = 6, wide: bool = False
) -> list[Segment]:
    """Read the lines stacked under an anchor: an address, or a description."""
    page = ctx.content.page(page_number)
    collected: list[Segment] = []
    bottom = anchor.box[3]
    tolerance = 0.02 * page.width
    for line in page.lines[after_line + 1 :]:
        aligned = [
            s
            for s in line.segments
            if (abs(s.box[2] - anchor.box[2]) < tolerance if anchor.rtl else abs(s.box[0] - anchor.box[0]) < tolerance)
        ]
        if not aligned:
            if line.box[1] - bottom > 2.2 * page.median_height:
                break
            continue
        segment = aligned[0]
        unit = max(segment.box[3] - segment.box[1], page.median_height)
        if segment.box[1] - bottom > 1.35 * unit or opens_with_label(segment.text):
            break
        collected.append(segment)
        bottom = segment.box[3]
        if len(collected) >= limit:
            break
    return collected


def address_from(
    ctx: Context, lines: list[Segment], label_words: list[Word], method: str = "labelled_block"
) -> Candidate | None:
    kept = []
    for segment in lines:
        if _CONTACT.search(segment.text):
            break
        kept.append(segment)
    if not kept or not any(re.search(r"\d", s.text) for s in kept):
        return None
    words = [w for s in kept for w in s.words]
    text = "\n".join(s.text for s in kept)
    confidence = Confidence.from_method(method)
    if re.search(r"\b\d{4,6}\b|\b[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}\b|\b[A-Z]\d[A-Z] ?\d[A-Z]\d\b", text):
        confidence.add("postcode", "The block contains a postal code", 0.08)
    return Candidate(text, confidence, method, words, text, label_words).finish()


def find_party(ctx: Context, wanted: list[Label]) -> tuple[Candidate | None, Candidate | None]:
    """Find a named party and the address printed under the name."""
    results: list[tuple[Candidate, Candidate | None]] = []
    parse = text_parser(maximum=90)
    for hit in find_label_hits(ctx.content, wanted):
        remainder = hit.segment.text[hit.end :].strip()
        candidate: Candidate | None = None
        address_anchor: Segment | None = None
        after = hit.line.index
        if remainder:
            candidate = _try_inline(hit, parse)
            if candidate:
                address_anchor = Segment.from_words(candidate.words)
        if candidate is None and not remainder:
            beside = next(iter(_neighbours(hit)), None)
            below = next(iter(_below(ctx.content, hit, 1)), None)
            # "Buyer | Supplier" with names underneath: the neighbour is a label, not a name.
            if beside is not None and not is_label(beside.text) and not (below and not is_label(below.text)):
                candidate, address_anchor = _try_segments(hit, [beside], parse, "label_beside"), beside
            elif below is not None:
                candidate, address_anchor = _try_segments(hit, [below], parse, "label_below"), below
                page = ctx.content.page(hit.line.page)
                after = next((ln.index for ln in page.lines if below in ln.segments), after)
        if candidate is None:
            continue
        candidate.confidence.add(
            *(
                c.SPECIFIC_LABEL
                if hit.strength == "specific"
                else ("label_ok", "The label is a usual one for this field", 0.02)
            )
        )
        if COMPANY.search(candidate.value):
            candidate.confidence.add("company_form", "The name contains a company form", 0.04)
        address = None
        if address_anchor is not None:
            address = address_from(ctx, collect_block(ctx, hit.line.page, after, address_anchor), hit.words)
        results.append((candidate, address))
    if not results:
        return None, None
    results.sort(key=lambda pair: (pair[0].confidence.raw, pair[1] is not None), reverse=True)
    note_agreement(ctx, [pair[0] for pair in results])
    name, address = results[0]
    return name.finish(), address


# A street or a town with its postal code. Never the name of a business.
_ADDRESS_LINE = re.compile(
    r"^\d{1,6}[,\s]+[^\W\d_]|\b[A-Z]{2}\s\d{5}(?:-\d{4})?\b|^\d{4,5}\s[A-ZÀ-Ý]|\b(?:suite|apt|floor|street|avenue|road|boulevard|rue|chemin)\b\.?\s*\d*$|"
    r"^(?:unit|suite|apt|floor|p\.?\s?o\.?\s+box)\b",
    re.IGNORECASE,
)


def _name_part(segment: Segment) -> Segment:
    """The name in "Au bon moulin SARL - 1242 chemin de l'olive - 84340 Malaucène"."""
    cut = re.search(r"\s+[-–—|•·]\s+(?=.*\d)", segment.text)
    if not cut or cut.start() < 3:
        return segment
    return Segment.from_words(segment.span.words_between(0, cut.start()))


def find_letterhead(ctx: Context, *, exclude: Iterable[str] = ()) -> tuple[Candidate | None, Candidate | None]:
    """Infer the issuer from the top of the first page when nothing labels it."""
    page = ctx.content.pages[0]
    excluded = {value.casefold() for value in exclude if value}
    median = page.median_height
    ranked: list[tuple[float, Line, Segment, list[tuple[str, str, float]]]] = []
    for line in page.lines[:14]:
        if line.box[1] > 0.33 * page.height:
            break
        for whole in line.segments:
            segment = _name_part(whole)
            text = segment.text.strip()
            letters = len(re.findall(r"[^\W\d_]", text))
            if letters < 3 or letters < 0.5 * len(text.replace(" ", "")) or len(text) > 70:
                continue
            if COMPANY.fullmatch(text):
                continue  # The second line of a wrapped name; it is joined below.
            if is_label(text) or _DOCUMENT_TITLES.match(text) or _CONTACT.search(text) or text.casefold() in excluded:
                continue
            if (text.endswith((":", ".")) and not COMPANY.search(text)) or find_dates(text):
                continue
            if _ADDRESS_LINE.search(text) or "#" in text or not re.search(r"[^\W\d_]{3}", text):
                continue
            if any(p.match(fold(text)) for p in _KNOWN_LABELS):
                continue
            height = max(w.height for w in segment.words)
            notes = []
            if height >= 1.2 * median:
                notes.append(("prominent", "It is among the largest text at the top of the page", 0.12))
            if COMPANY.search(text):
                notes.append(("company_form", "The name contains a company form", 0.12))
            follows = _address_follows(page, line, segment)
            if follows:
                notes.append(("address_near", "An address is printed near it", 0.04))
            certainty = [w.confidence for w in segment.words if w.confidence is not None]
            unsure = 1.5 * (1 - sum(certainty) / len(certainty)) if certainty else 0.0
            ranked.append(
                (
                    min(height / median, 3)
                    + (0.8 if COMPANY.search(text) else 0)
                    + (0.6 if follows else 0)
                    # Logos and stamps come out of OCR as unlikely words.
                    - unsure
                    - line.box[1] / page.height,
                    line,
                    segment,
                    notes,
                )
            )
    if not ranked:
        return None, None
    _, line, segment, notes = max(ranked, key=lambda item: item[0])

    words, value, last_line = list(segment.words), segment.text.strip(), line.index
    following = collect_block(ctx, 1, line.index, segment, limit=6)
    height = max(w.height for w in segment.words)
    # A long name may wrap: same size, same edge, immediately below.
    if (
        following
        and segment.words[-1] in line.words
        and abs(max(w.height for w in following[0].words) - height) < 0.12 * height
        and height > 1.15 * median
        and not opens_with_label(following[0].text)
        and not _ADDRESS_LINE.search(following[0].text)
    ):
        words += following[0].words
        value = f"{value} {following[0].text}"
        last_line = next(ln.index for ln in page.lines if following[0] in ln.segments)
        if COMPANY.search(following[0].text):
            notes.append(("company_form", "The name contains a company form", 0.12))
        anchor = following[0]
    else:
        anchor = segment
    confidence = Confidence.from_method("page_position")
    for note in dict.fromkeys(notes):
        confidence.add(*note)
    address_lines = _lines_under(ctx, last_line, anchor)
    address = address_from(ctx, address_lines, [], "page_position")
    if not notes and not address and line.index > 0:
        # Nothing but its position suggests this is a name. Leave the field empty instead.
        return None, None
    if address:
        confidence.factors = [item for item in confidence.factors if item.code != "address_near"]
        confidence.add("address_follows", "An address is printed directly under it", 0.08)
    if ctx.content.flow.text.casefold().count(value.casefold()) > 1:
        confidence.add(*c.REPEATED)
    return Candidate(value, confidence, "page_position", words, value).finish(), address


def _address_follows(page: Page, line: Line, segment: Segment) -> bool:
    for below in page.lines[line.index + 1 : line.index + 3]:
        for other in below.segments:
            if _aligned(other, segment, page.width) and (
                _ADDRESS_LINE.search(other.text)
                or re.match(r"\W*(?:address|adresse|العنوان)\b", other.text, re.IGNORECASE)
            ):
                return True
    return False


def _lines_under(ctx: Context, line_index: int, anchor: Segment) -> list[Segment]:
    """Address lines under a letterhead: left-aligned, or centred on receipts."""
    page = ctx.content.pages[0]
    aligned = collect_block(ctx, 1, line_index, anchor, limit=5)
    # Letterheads often leave a larger gap between name and address.
    if not aligned:
        center = (anchor.box[0] + anchor.box[2]) / 2
        bottom = anchor.box[3]
        for line in page.lines[line_index + 1 : line_index + 7]:
            segment = next(
                (
                    s
                    for s in line.segments
                    if abs(s.box[0] - anchor.box[0]) < 0.02 * page.width
                    or abs((s.box[0] + s.box[2]) / 2 - center) < 0.03 * page.width
                ),
                None,
            )
            if segment is None:
                continue
            if (
                segment.box[1] - bottom > 2.6 * page.median_height
                or opens_with_label(segment.text)
                or find_dates(segment.text)
            ):
                break
            aligned.append(segment)
            bottom = segment.box[3]
    return aligned


# --------------------------------------------------------------------- money


def find_currency_candidate(ctx: Context, near: Candidate | None, label_hits: list[Label]) -> Candidate | None:
    """Prefer an explicit currency field, then the mark on the total, then any mark on the page."""

    def parse(text: str) -> Parsed | None:
        found = find_currency(text)
        return (found[0], found[1], found[2], [c.VALID_FORMAT]) if found and found[0] != "$" else None

    labelled = best(find_labelled(ctx, label_hits, parse))
    if labelled:
        return labelled
    if near is not None and near.words:
        page = ctx.content.page(near.words[0].page)
        for line in page.lines:
            if near.words[0] in line.words:
                for segment in line.segments:
                    if near.words[0] in segment.words and (found := find_currency(segment.text)):
                        return _currency(
                            ctx, found[0], segment.span.words_between(found[1], found[2]), segment.text, True
                        )
    found = find_currency(ctx.content.flow.text)
    if found:
        words = ctx.content.flow.words_between(found[1], found[2])
        return _currency(ctx, found[0], words, " ".join(w.text for w in words), False)
    return None


def _currency(ctx: Context, code: str, words: list[Word], evidence: str, on_total: bool) -> Candidate:
    confidence = Confidence.from_method("currency_symbol")
    if on_total:
        confidence.add("on_total", "It is written next to the total", 0.12)
    if code == "$":
        text = ctx.content.text
        if re.search(r"\b[A-Z]{2} \d{5}(?:-\d{4})?\b", text):
            code = "USD"
            confidence.add("address_country", "A United States postal address supports US dollars", -0.04)
        elif re.search(r"\b[A-Z]\d[A-Z] ?\d[A-Z]\d\b", text):
            code = "CAD"
            confidence.add("address_country", "A Canadian postal address supports Canadian dollars", -0.06)
        else:
            code = ctx.preferred_currency if ctx.preferred_currency in DOLLAR_CURRENCIES else "USD"
            confidence.add(*c.AMBIGUOUS_CURRENCY)
    return Candidate(code, confidence, "currency_symbol", words, evidence).finish()


@dataclass
class Totals:
    subtotal: Candidate | None = None
    tax: Candidate | None = None
    total: Candidate | None = None
    discount: Candidate | None = None
    charges: Candidate | None = None


def _sum_of(lines: list[Candidate], label: str) -> Candidate:
    combined = Confidence.from_method(lines[0].method).add("sum_of_lines", label, 0.0)
    return Candidate(
        sum((item.value for item in lines), Decimal(0)),
        combined,
        lines[0].method,
        [w for item in lines for w in item.words],
        "\n".join(item.evidence for item in lines),
        [w for item in lines for w in item.label_words],
    ).finish()


def reconcile_totals(
    subtotals: list[Candidate],
    taxes: list[Candidate],
    totals: list[Candidate],
    discounts: list[Candidate] | None = None,
    charges: list[Candidate] | None = None,
) -> Totals:
    """Choose the amounts that agree with each other, when any do.

    Subtotal, less a discount, plus shipping and other charges, plus tax, makes the total.
    Several tax lines may add up to the tax. Prices may already include it.
    """
    tax_options: list[Candidate | None] = list(taxes)
    # Several tax lines, for example federal and provincial, or one line for each rate.
    distinct = list({(t.words[0].page, t.words[0].y0): t for t in taxes if t.words}.values())
    if len(distinct) > 1:
        tax_options.append(_sum_of(distinct, "Sum of the tax lines on the document"))
    discount, charge = best(discounts or []), best(charges or [])

    ranked: list[tuple[float, Totals, tuple[str, str, float]]] = []
    for subtotal in subtotals:
        for total in totals:
            if total.value == 0:
                continue
            for tax in tax_options:
                for less in {id(discount): discount, id(None): None}.values():
                    for more in {id(charge): charge, id(None): None}.values():
                        expected = subtotal.value + tax.value
                        expected += (more.value if more else 0) - (abs(less.value) if less else 0)
                        if abs(expected - total.value) > rounding(subtotal.value, tax.value, total.value):
                            continue
                        note = c.ARITHMETIC_AGREES
                        if less or more:
                            note = (note[0], "The amounts add up, with the printed discount or charges", note[2])
                        score = subtotal.score + tax.score + total.score - 0.1 * (bool(less) + bool(more))
                        ranked.append((score, Totals(subtotal, tax, total, less, more), note))
            if tax_options and subtotal.value == total.value and not ranked:
                tax = best(taxes)
                if 0 < tax.value < Decimal("0.4") * total.value:
                    note = ("tax_included", "The total equals the subtotal, so the prices already include tax", 0.04)
                    ranked.append((0.0, Totals(subtotal, tax, total, discount, charge), note))
    if ranked:
        _, chosen, note = max(ranked, key=lambda option: option[0])
        for item in (chosen.subtotal, chosen.tax, chosen.total):
            item.confidence.add(*note)
        chosen.discount, chosen.charges = chosen.discount or discount, chosen.charges or charge
        return chosen

    found = Totals(best(subtotals), best(taxes), best(totals), discount, charge)
    if found.subtotal and found.total and not found.tax:
        expected = found.subtotal.value - (abs(discount.value) if discount else 0) + (charge.value if charge else 0)
        if (discount or charge) and abs(expected - found.total.value) <= rounding(
            found.subtotal.value, found.total.value
        ):
            for item in (found.subtotal, found.total):
                item.confidence.add(*c.ARITHMETIC_AGREES)
    elif found.subtotal and found.tax and found.total:
        for item in (found.subtotal, found.tax, found.total):
            item.confidence.add(*c.ARITHMETIC_CONFLICT)
    return found


_PERCENT = re.compile(r"(\d{1,2}(?:[.,]\d{1,3})?)\s?%")


def find_tax_lines(ctx: Context, wanted: list[Label], parse: Parser) -> list[Candidate]:
    """Tax amounts. A tax row may also print the rate and the amount it applies to."""
    found: list[Candidate] = []
    for hit in find_label_hits(ctx.content, wanted):
        remainder = hit.segment.text[hit.end :]
        cells: list[tuple[Segment, int, Any]] = [(hit.segment, hit.end, amount) for amount in ctx.amounts(remainder)]
        for segment in _neighbours(hit):
            if is_label(segment.text) or opens_with_label(segment.text):
                break
            cells += [(segment, 0, amount) for amount in ctx.amounts(segment.text)]
        cells = [cell for cell in cells if cell[2].has_decimals or cell[2].has_currency] or cells
        row = " ".join([hit.segment.text, *(segment.text for segment in _neighbours(hit))])
        rate = _PERCENT.search(row)
        if len(cells) < 2:
            continue
        chosen, notes = cells[-1], [c.VALID_FORMAT]
        if rate:
            percent = Decimal(rate[1].replace(",", ".")) / 100
            for index, tax in enumerate(cells[1:], start=1):
                if any(
                    abs(abs(base[2].value) * percent - abs(tax[2].value)) <= Decimal("0.02") for base in cells[:index]
                ):
                    chosen = tax
                    notes.append(("rate_agrees", "The rate times the amount before tax gives this tax", 0.08))
                    break
        segment, offset, amount = chosen
        words = segment.span.words_between(offset + amount.start, offset + amount.end)
        method = "label_inline" if segment is hit.segment else "label_beside"
        candidate = _candidate(amount.value, method, notes, words, hit, " ".join(row.split()))
        if hit.strength == "specific":
            candidate.confidence.add(*c.SPECIFIC_LABEL)
        found.append(candidate.finish())
    rows = {(item.label_words[0].page, item.label_words[0].y0) for item in found if item.label_words}
    simple = [
        item
        for item in find_labelled(ctx, wanted, parse)
        if not item.label_words or (item.label_words[0].page, item.label_words[0].y0) not in rows
    ]
    return found + simple
