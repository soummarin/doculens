"""Contract fields. Contracts are prose, so this module works on sentences and clause headings."""

import re

from app.services.extraction import confidence as c
from app.services.extraction.finders import (
    COMPANY,
    Candidate,
    Context,
    from_flow,
    sentence_around,
    sentence_bounds,
)
from app.services.extraction.parsers import ParsedDate, find_currency, find_dates
from app.services.extraction.party_names import find_parties
from app.services.layout import Line, Page, Word

_TITLE = re.compile(
    r"agreement|contract|lease|memorandum|terms of|contrat|convention|accord|bail|عقد|اتفاقية|اتفاق", re.IGNORECASE
)

# English introductions are read by party_names. These two cover French and Arabic.
_PARTIES = [
    re.compile(
        r"\bentre\b\s*:?\s*(?P<a>[^,(;\n]{2,90}?)\s*(?=[,(;]|\set\s)(?P<mid>.{0,420}?)(?:[),;]\s*|\s)et\s+(?P<b>[A-ZÀ-Ý][^,(;\n]{1,90}?)\s*(?=[,(;.]|\n)",
        re.DOTALL | re.IGNORECASE,
    ),
    re.compile(
        r"\bبين\b\s*:?\s*(?P<a>[^،,(؛\n]{2,90}?)\s*(?=[،,(؛]|\sو)(?P<mid>.{0,300}?)(?:[)،,؛]\s*|\s)و\s*(?P<b>[^،,(؛\n]{2,90}?)\s*(?=[،,(؛.]|\n)",
        re.DOTALL,
    ),
]
_EFFECTIVE = re.compile(
    r"tak(?:es?|ing)\s+effect|effective|commenc\w+|\bbegin(?:s|ning)?\b|\bas\s+of\b|start(?:s|ing)?\s+(?:on|date)|entre\w*\s+en\s+vigueur|prend(?:ra)?\s+effet|à\s+compter\s+du|اعتبار[اًً]*\s+من|يسري|يبدأ",
    re.IGNORECASE,
)
_END = re.compile(
    r"\buntil\b|expir\w+|terminat\w+\s+on|conclud(?:e|es|ing)(?:\s+on)?|\bending\b|\bends?\s+on\b|end\s+date|\bthrough\b|jusqu'au|prend(?:ra)?\s+fin|arrive\s+à\s+échéance|ينتهي|حتى",
    re.IGNORECASE,
)
_VALUE = re.compile(
    r"(?:total\s+)?contract\s+(?:value|price|sum|amount)|total\s+(?:fees?|price|amount|consideration|value|compensation)|aggregate\s+(?:fees?|amount|value)|"
    r"(?:montant|prix|valeur)\s+(?:total\w*|global\w*|du\s+contrat)|قيمة\s+العقد|المبلغ\s+الإجمالي",
    re.IGNORECASE,
)
_RENEWAL = re.compile(
    r"\brenew(?:s|al|ed|able)?\b|\b(?:term|agreement|contract|lease)\b[^.;]{0,50}\b(?:may|shall|will|can)\s+(?:also\s+)?be\s+(?:\w+ly\s+)?extended\b|"
    r"\bextend\s+(?:the|this)\s+(?:initial\s+)?(?:term|agreement|contract|lease)\b|"
    r"\bcontinue\s+(?:in\s+(?:full\s+force\s+and\s+)?effect\s+)?(?:for\s+successive|from\s+(?:year|month)\s+to|for\s+a\s+period\s+of[^.;]{0,80}thereafter)|"
    r"reconduction|renouvel\w+|reconduit\w*|تجديد|يتجدد",
    re.IGNORECASE,
)

_HEADING = re.compile(
    r"^(?:(?:article|clause|section|المادة|البند)\s+)?(?:\d{1,2}(?:\.\d{1,2})?|[IVX]{1,5})\s*[.):–-]?\s+(?P<title>[^\W\d_][^.;:]{2,70})$|^(?:article|clause|section)\s+\d{1,2}\s*[-–:.]\s*(?P<title2>.{3,70})$",
    re.IGNORECASE,
)
_CATEGORIES = [
    ("Termination", r"terminat|résiliation|إنهاء|فسخ"),
    ("Confidentiality", r"confidential|non-?disclosure|confidentialité|السرية"),
    ("Liability", r"liabilit|indemni|warrant|responsabilité|garantie|المسؤولية"),
    ("Governing law", r"governing law|jurisdiction|applicable law|droit applicable|juridiction|القانون"),
    ("Dispute resolution", r"dispute|arbitration|litige|arbitrage|النزاع"),
    ("Payment", r"\bfees?\b|payment|price|compensation|remuneration|prix|paiement|rémunération|الدفع|المقابل"),
    ("Renewal", r"renew|renouvellement|reconduction|التجديد"),
    ("Term", r"^term$|^term and|duration|^durée|المدة"),
    ("Intellectual property", r"intellectual|ownership|propriété intellectuelle|الملكية"),
    ("Data protection", r"data protection|privacy|données|البيانات"),
    ("Force majeure", r"force majeure|القوة القاهرة"),
]


def _title(ctx: Context) -> Candidate | None:
    page = ctx.content.pages[0]
    best_line: tuple[float, Line] | None = None
    for line in page.lines[:12]:
        text = line.text.strip()
        if not 4 <= len(text) <= 110 or text.endswith((",", ";")):
            continue
        rank = line.height / page.median_height + (1.2 if _TITLE.search(text) else 0) - line.box[1] / page.height
        if best_line is None or rank > best_line[0]:
            best_line = (rank, line)
    if best_line is None:
        return None
    line = best_line[1]
    lines = _title_lines(page, line)
    text = " ".join(" ".join(item.text.split()) for item in lines)
    confidence = c.Confidence.from_method("page_position")
    if _TITLE.search(text):
        confidence.add("title_word", "It contains a word used in contract titles", 0.22)
    if line.height >= 1.2 * page.median_height:
        confidence.add("prominent", "It is among the largest text at the top of the page", 0.14)
    words = [word for item in lines for word in item.words]
    return Candidate(text, confidence, "page_position", words, text).finish()


_NOT_TITLE = re.compile(
    r"^\W*(?:exhibit|annex|appendix|schedule|execution\s+(?:copy|version)|confidential|by\s+and|between|among|dated|page|source|table\s+of|"
    r"this\s|entre|بين|private\s+and)\b|\d{4}|\[|\*{2}|_{3}|-{4}",
    re.IGNORECASE,
)


def _title_lines(page: Page, chosen: Line) -> list[Line]:
    """A long title is often set over several centred lines of the same size."""
    lines = [chosen]

    def belongs(line: Line, neighbour: Line) -> bool:
        text = line.text.strip()
        gap = max(line.box[1], neighbour.box[1]) - min(line.box[3], neighbour.box[3])
        centred = abs((line.box[0] + line.box[2]) - (neighbour.box[0] + neighbour.box[2])) < 0.05 * page.width
        return (
            centred
            and gap < 1.6 * neighbour.height
            and abs(line.height - neighbour.height) < 0.12 * neighbour.height
            and text.isupper() == neighbour.text.strip().isupper()
            and 2 <= len(text) <= 80
            and not text.endswith((".", ":", ";"))
            and not _NOT_TITLE.search(text)
            and not COMPANY.search(text)
            and (text.isupper() or text.istitle() or neighbour.height > 1.15 * page.median_height)
        )

    for step in (-1, 1):
        index = chosen.index + step
        while 0 <= index < len(page.lines) and len(lines) < 5:
            line = page.lines[index]
            if not belongs(line, lines[0] if step < 0 else lines[-1]):
                break
            lines.insert(0 if step < 0 else len(lines), line)
            index += step
    return lines


def _clean_party(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip(" :;,-\"“”'")
    return re.sub(r"^(?:the\s+(?=[A-Z])|la société\s+|شركة:\s*)", "", name)


def _parties(ctx: Context) -> Candidate | None:
    named = find_parties(ctx.content.flow.text)
    if named:
        flow = ctx.content.flow
        confidence = c.Confidence.from_method("sentence_pattern")
        if all(item.company_form for item in named):
            confidence.add("company_form", "Every name contains a company form", 0.08)
        if all(item.defined_role for item in named):
            confidence.add("defined_term", "The names are followed by a defined role", 0.08)
        words = [word for item in named for word in flow.words_between(item.start, item.end)]
        evidence = "\n".join(" ".join(flow.text[item.start : item.end].split()) for item in named)
        return Candidate([item.name for item in named], confidence, "sentence_pattern", words, evidence).finish()

    text = ctx.content.flow.text[:5000]
    for pattern in _PARTIES:
        for match in pattern.finditer(text):
            names = [_clean_party(match["a"]), _clean_party(match["b"])]
            if any(len(name) < 3 or len(name) > 100 for name in names) or names[0] == names[1]:
                continue
            words = ctx.content.flow.words_between(*match.span("a")) + ctx.content.flow.words_between(*match.span("b"))
            confidence = c.Confidence.from_method("sentence_pattern")
            if all(COMPANY.search(name) for name in names):
                confidence.add("company_form", "Both names contain a company form", 0.08)
            if re.search(r"[(\"“]\s*(?:the\s+)?[\"“]?[A-ZÀ-Ý]", match["mid"]):
                confidence.add("defined_term", "The names are followed by a defined role", 0.08)
            evidence = " ".join(text[match.start() : match.end()].split())
            return Candidate(names, confidence, "sentence_pattern", words, evidence).finish()
    return None


_DEFINED_AS_EFFECTIVE = re.compile(r"\s*,?\s*\(\s*(?:the\s+)?[\"“”‘’']+\s*effective\s+date", re.IGNORECASE)


def _cued_date(ctx: Context, dates: list[ParsedDate], cue: re.Pattern[str], rival: re.Pattern[str]) -> Candidate | None:
    """Pick the date whose own sentence introduces it with the right words."""
    text = ctx.content.flow.text
    options: list[tuple[int, ParsedDate]] = []
    for date in dates:
        before = text[max(0, date.start - 110) : date.start]
        # Only the current sentence counts.
        before = re.split(r"[.;](?=\s)", before)[-1]
        cues = list(cue.finditer(before))
        if not cues:
            continue
        rivals = list(rival.finditer(before))
        if rivals and rivals[-1].start() > cues[-1].start():
            continue
        distance = len(before) - cues[-1].end()
        # "until 31 December" may concern a trial or an invoice. The agreement itself comes first.
        options.append((distance if _ABOUT_THE_AGREEMENT.search(before) else distance + 15, date))
    if not options:
        return None
    distance, date = min(options, key=lambda option: option[0])
    notes = [c.VALID_FORMAT]
    if distance <= 25:
        notes.append(("close_cue", "The introducing words are right next to the date", 0.10))
    if date.ambiguous and not ctx.date_order_known:
        notes.append(c.AMBIGUOUS_DATE)
    if len({option[1].value for option in options}) > 1:
        notes.append(c.COMPETING)
    return from_flow(ctx, date.start, date.end, date.value.isoformat(), "sentence_pattern", notes)


def _effective_date(ctx: Context, dates: list[ParsedDate]) -> Candidate | None:
    """The date the document itself defines as effective, or one that is introduced as such."""
    text = ctx.content.flow.text
    uncertain = [c.AMBIGUOUS_DATE] if not ctx.date_order_known else []

    def candidate(date: ParsedDate, note: tuple[str, str, float]) -> Candidate:
        notes = [c.VALID_FORMAT, note, *(uncertain if date.ambiguous else [])]
        return from_flow(ctx, date.start, date.end, date.value.isoformat(), "sentence_pattern", notes)

    for date in dates:
        if _DEFINED_AS_EFFECTIVE.match(text, date.end):
            return candidate(date, ("defined_term", "The document defines this date as the effective date", 0.16))
    # The opening says when the agreement starts. Later clauses mention many other dates.
    opening = [date for date in dates if date.start < 3000]
    return _cued_date(ctx, opening, _EFFECTIVE, _END) or _cued_date(ctx, dates, _EFFECTIVE, _END)


def _value(ctx: Context) -> tuple[Candidate | None, Candidate | None]:
    text = ctx.content.flow.text
    for cue in _VALUE.finditer(text):
        window = re.split(r"[.;](?=\s)", text[cue.end() : cue.end() + 140])[0]
        amounts = [a for a in ctx.amounts(window) if a.has_currency or a.has_decimals]
        if not amounts:
            continue
        start, end = cue.end() + amounts[0].start, cue.end() + amounts[0].end
        notes = [c.VALID_FORMAT]
        if amounts[0].start <= 25:
            notes.append(("close_cue", "The introducing words are right next to the amount", 0.10))
        value = from_flow(ctx, start, end, amounts[0].value, "sentence_pattern", notes)
        found = find_currency(text[start : end + 12])
        currency = None
        if found:
            code = found[0]
            extra: list[tuple[str, str, float]] = [("on_total", "It is written next to the contract value", 0.12)]
            if code == "$":
                code = ctx.preferred_currency if ctx.preferred_currency in {"USD", "CAD", "AUD", "NZD"} else "USD"
                extra.append(c.AMBIGUOUS_CURRENCY)
            currency = from_flow(ctx, start + found[1], start + found[2], code, "currency_symbol", extra)
        return value, currency
    return None, None


_RENEWAL_TERMS = re.compile(
    r"automatic|unless|notice|successive|additional\s+(?:term|period|year)|further\s+(?:term|period)|months?|years?|"
    r"tacite|sauf|préavis|تلقائي|إشعار",
    re.IGNORECASE,
)
_ABOUT_THE_AGREEMENT = re.compile(
    r"\b(?:agreement|contract|lease|term|licen[cs]e|franchise|period|option)\b|contrat|accord|bail|عقد|اتفاق", re.I
)


def _renewal(ctx: Context) -> Candidate | None:
    text = ctx.content.flow.text
    ranked: list[tuple[int, int, int]] = []
    for match in _RENEWAL.finditer(text):
        left, right = sentence_bounds(text, match.start(), match.end())
        sentence = " ".join(text[left:right].split())
        # A heading, a line of the table of contents or a definition names renewal without stating its terms.
        if len(sentence) < 25 or _HEADING.match(sentence) or any((left, right) == item[1:] for item in ranked):
            continue
        if re.search(
            r"(?:\.\s?){4}|(?:\s\d{1,3}\s\d{1,2}\.\d.*){2}|shall\s+have\s+the\s+meaning|\bwhereas\b",
            sentence,
            re.IGNORECASE,
        ):
            continue
        terms = len({found.group().casefold() for found in _RENEWAL_TERMS.finditer(sentence)})
        if not terms or not _ABOUT_THE_AGREEMENT.search(sentence):
            continue
        ranked.append(
            (terms + 2 * bool(re.search(r"\brenew|tacite|تجديد|يتجدد", sentence, re.IGNORECASE)), left, right)
        )
    if not ranked:
        return None
    strongest = max(ranked, key=lambda item: item[0])
    # The sentence after it usually completes the terms (notice, number of renewals).
    ranges = sorted({strongest[1:], *(item[1:] for item in ranked if 0 <= item[1] - strongest[2] < 5)})[:2]
    value = " ".join(" ".join(text[left:right].split()) for left, right in ranges)
    confidence = c.Confidence.from_method("sentence_pattern")
    if re.search(r"automatic|unless|notice|tacite|sauf|تلقائي", value, re.IGNORECASE):
        confidence.add("states_terms", "The wording states how renewal works", 0.12)
    words = [w for left, right in ranges for w in ctx.content.flow.words_between(left, right)]
    return Candidate(value, confidence, "sentence_pattern", words, value).finish()


def _clauses(ctx: Context) -> Candidate | None:
    lines = ctx.content.lines
    headings: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        match = _HEADING.match(line.text.strip())
        if match:
            headings.append((index, (match["title"] or match["title2"]).strip()))
    clauses: list[dict] = []
    words: list[Word] = []
    for position, (index, title) in enumerate(headings):
        category = next((name for name, pattern in _CATEGORIES if re.search(pattern, title, re.IGNORECASE)), None)
        if category is None:
            continue
        end = headings[position + 1][0] if position + 1 < len(headings) else min(len(lines), index + 12)
        body = " ".join(" ".join(line.text.split()) for line in lines[index + 1 : end])
        body = body if len(body) <= 600 else body[:600].rsplit(" ", 1)[0] + " …"
        clauses.append({"heading": title, "category": category, "text": body, "page": lines[index].page})
        words += lines[index].words
    if not clauses:
        return None
    confidence = c.Confidence.from_method("clause_heading")
    if len(headings) >= 4:
        confidence.add("numbered_series", "The headings form a regular numbered series", 0.12)
    evidence = "\n".join(clause["heading"] for clause in clauses)
    return Candidate(clauses, confidence, "clause_heading", words, evidence).finish()


def dates_mentioned(ctx: Context, limit: int = 20) -> Candidate | None:
    dates = find_dates(ctx.content.flow.text, day_first=ctx.day_first)
    notes: list[dict] = []
    words: list[Word] = []
    seen = set()
    for date in dates:
        context = sentence_around(ctx, date.start, date.end)
        key = (date.value, context)
        if key in seen:
            continue
        seen.add(key)
        found = ctx.content.flow.words_between(date.start, date.end)
        notes.append({"date": date.value.isoformat(), "context": context, "page": found[0].page})
        words += found
    if not notes:
        return None
    notes = notes[:limit]
    factors = [c.VALID_FORMAT]
    if any(d.ambiguous for d in dates) and not ctx.date_order_known:
        factors.append(c.AMBIGUOUS_DATE)
    confidence = c.Confidence.from_method("text_pattern")
    for factor in factors:
        confidence.add(*factor)
    return Candidate(notes, confidence, "text_pattern", words, "\n".join(n["context"] for n in notes[:4])).finish()


def extract(ctx: Context) -> dict[str, Candidate | None]:
    dates = find_dates(ctx.content.flow.text, day_first=ctx.day_first)
    value, currency = _value(ctx)
    return {
        "contract_title": _title(ctx),
        "parties": _parties(ctx),
        "effective_date": _effective_date(ctx, dates),
        "end_date": _cued_date(ctx, dates, _END, _EFFECTIVE),
        "contract_value": value,
        "currency": currency,
        "renewal_terms": _renewal(ctx),
        "important_dates": dates_mentioned(ctx),
        "clauses": _clauses(ctx),
    }
