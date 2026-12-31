"""Reads who a contract is between, from the wording that introduces the parties.

English agreements follow a few conventions, and this module knows those:

    between Halden LLC, a Delaware company ("Halden"), and Corbeau, Inc. (the "Client")
    PARTIES  (1) Halden Limited, whose registered office is ...  (2) Rowan Ash of ...
    Party A (Shipper): Halden Co., Ltd.   Party B (Carrier): Corbeau Ltd.

A name counts when it stands where a party is expected, and something confirms it: a
company form, a defined role in brackets, or wording such as "a Delaware corporation".
"""

import re
from dataclasses import dataclass

_FORMS = (
    r"Incorporated|Inc|L\.?L\.?C|L\.?L\.?P|L\.?P|P\.?L\.?C|Corporation|Corp|Company|Limited|Ltd|Co|GmbH(?:\s*&\s*Co\.?\s*KG)?|"
    r"KGaA|KG|A\.?G|S\.?A\.?R\.?L|S\.?A\.?S|S\.?\s?A|N\.?V|B\.?V|A\.?B|A/S|ASA|Oy|S\.?p\.?A|S\.?R\.?L|P(?:te|ty|vt)|Trust|"
    r"Bank|Fund|University|Foundation|Association|Partnership|Partners|Society"
)
_FORM = re.compile(rf"(?<![\w.])(?:{_FORMS})(?![\w])\.?", re.IGNORECASE)
_COMMA_FORM = re.compile(rf"\s*,\s*(?:{_FORMS})(?![\w])\.?", re.IGNORECASE)
_WORD = re.compile(r"(?:[A-ZÀ-ÖØ-Þ0-9][\w.&'’/+-]*|&|[a-z][A-Z]\w+(?:\.\w+)*)")
_LINK = re.compile(r"\s+(?:of(?:\s+the)?|the|for|de(?:\s+la)?|du|des|van|von|y)(?=\s+[A-ZÀ-Þ])")
_GAP = re.compile(r"\s+")

_OPENING = re.compile(
    r"(?i:\b(?:by\s+and\s+)?(?:between|among(?:st)?)\b\s*:?|\bpart(?:y|ies)\s+(?:to|of)\s+(?:this|the)\s+\w+\s+(?:are|is|shall\s+be)\b\s*:?)|"
    r"\bPARTIES\b\s*:?"
)
_CLOSING = re.compile(
    r"\bwhereas\b|w\s?i\s?t\s?n\s?e\s?s\s?s\s?e\s?t\s?h|\br\s?e\s?c\s?i\s?t\s?a\s?l\s?s?\b|\bbackground\b|\bpreamble\b|\bnow,?\s+therefore\b|"
    r"\bit\s+is\s+(?:hereby\s+)?agreed\b|\bagreed\s+terms\b|\btable\s+of\s+contents\b|\bin\s+consideration\b|\bwith\s+respect\s+to\b|"
    r"\bfor\s+the\s+purpose\b|\b(?:each|both)\s+of\s+the\s+foregoing\b|\n\s*1\.\s",
    re.IGNORECASE,
)
_ROLE = re.compile(
    r"\s*,?\s*\(\s*(?:(?:the|each|hereinafter|hereafter|collectively|referred|called|as|to|an?)\s+)*[\"“”‘’']", re.I
)
_DESCRIPTION = re.compile(
    r"\s*,?\s*(?:an?\s+[\w\s.,&-]{0,60}?(?:company|corporation|partnership|trust|individual|association|bank|entity|body)\b|"
    r"(?:is\s+)?(?:a|an)\s+(?:company|corporation|individual)|having\s|with\s+(?:its|a|an|principal|offices?)\b|whose\s|located\s|"
    r"organi[sz]ed\s|incorporated\s|residing\s|together\s+with\s|herein\s?after\b|on\s+behalf\s+of\s|in\s+(?:his|her|its|their)\s)",
    re.IGNORECASE,
)
# What may stand directly before a party.
_BEFORE = re.compile(
    r"(?:\)\s*[,;.]?|;|(?:^|[\s,;.)-])and\s*[:-]*|(?:^|\s)\(?\d{1,2}[).])\s*(?:and\s+)?$", re.IGNORECASE
)
_LETTERED = re.compile(r"\bPart(?:y|ie)\s+[A-F1-6]\s*(?:\([^)]{1,40}\))?\s*:\s*")
_NOT_A_NAME = re.compile(
    r"^(?:this|the\s+(?:part(?:y|ies)|effective|undersigned|persons)|part(?:y|ies)|agreement|effective\s+date|exhibit|schedule|section|article|"
    r"state|company\s+number|address|suite|floor|its|each|all)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PartyName:
    name: str
    start: int
    end: int
    company_form: bool
    defined_role: bool


def _hide(text: str, pattern: str) -> str:
    """Blank out matches without moving anything, so positions stay valid."""
    return re.sub(pattern, lambda match: " " * len(match.group()), text, flags=re.DOTALL)


def _name_at(text: str, start: int) -> tuple[int, bool] | None:
    """Where the name that starts here ends, and whether it has a company form."""
    article = re.compile(r"the\s+(?=[A-ZÀ-Þ])", re.IGNORECASE).match(text, start)
    position = article.end() if article else start
    first = _WORD.match(text, position)
    if not first or not re.search(r"[^\W\d_]", first.group()):
        return None
    end = first.end()
    formed = bool(_FORM.fullmatch(first.group()))
    while True:
        comma = _COMMA_FORM.match(text, end)
        if comma:
            end, formed = comma.end(), True
            continue
        link = _LINK.match(text, end)
        gap = _GAP.match(text, link.end() if link else end)
        word = _WORD.match(text, gap.end()) if gap else None
        if not word or word.group().casefold() == "and" or "\n\n" in gap.group():
            break
        # After "Inc." only another form may follow ("Co. KG", "Pte. Ltd.").
        is_form = bool(_FORM.fullmatch(word.group()))
        if (
            formed
            and not is_form
            and re.search(r"\.$|LLC$|LLP$|LP$|Ltd$|Limited$|INC$", text[start:end], re.IGNORECASE)
        ):
            break
        end, formed = word.end(), formed or is_form
        if end - start > 110:
            return None
    # "Town of Vinton, Virginia, a Virginia municipal corporation"
    if not formed and (place := re.compile(r",\s+[A-ZÀ-Þ][\w ]{2,24}(?=,\s+an?\s)").match(text, end)):
        end = place.end()
    return end, formed


def _clean(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip(" :;,-\"“”'")
    return re.sub(r"^the\s+(?=[A-Z])", "", name, flags=re.IGNORECASE) if not re.match(r"The\s", name) else name


def _collect(original: str, masked: str, offset: int, *, need_role: bool = False) -> list[PartyName]:
    found: list[PartyName] = []
    position = 0
    while position < len(masked):
        start = re.compile(r"(?<![\w.])(?:the\s+)?[A-ZÀ-Þa-z0-9]", re.IGNORECASE).search(masked, position)
        if not start:
            break
        begin = start.start()
        named = _name_at(masked, begin)
        expected = not masked[:begin].strip(" \n:-") or bool(
            _BEFORE.search(masked[:begin]) or _BEFORE.search(original[:begin])
        )
        if named is None or not expected:
            position = begin + max(1, len(re.compile(r"[\w.&'’-]*").match(masked, begin).group()))
            continue
        end, formed = named
        role = bool(_ROLE.match(original, end))
        numbered = bool(re.search(r"\(\d{1,2}\)\s*$", original[:begin]))
        described = bool(_DESCRIPTION.match(original, end))
        name = _clean(original[begin:end])
        confirmed = role if need_role else formed or role or described or numbered
        if confirmed and 3 <= len(name) <= 110 and not _NOT_A_NAME.match(name):
            found.append(PartyName(name, offset + begin, offset + end, formed, role))
        position = end
    return found


def _distinct(found: list[PartyName]) -> list[PartyName]:
    seen: dict[str, PartyName] = {}
    for item in found:
        seen.setdefault(re.sub(r"\W", "", item.name).casefold(), item)
    return list(seen.values())


def find_parties(text: str, limit: int = 9000) -> list[PartyName]:
    """The parties in the order they are named, or an empty list when fewer than two are found."""
    # Typewritten agreements underline words with rows of dashes between the lines.
    text = _hide(text[:limit], r"-{3,}|_{3,}")
    options: list[list[PartyName]] = []

    lettered = []
    for match in _LETTERED.finditer(text):
        named = _name_at(text, match.end())
        if named:
            name = _clean(text[match.end() : named[0]])
            lettered.append(PartyName(name, match.end(), named[0], named[1], True))
    options.append(_distinct(lettered))

    for opening in _OPENING.finditer(text):
        rest = text[opening.end() : opening.end() + 2600]
        closing = _CLOSING.search(rest)
        region = rest[: closing.start()] if closing else rest[:1400]
        # Definitions in brackets are read separately. Numbers such as "(1)" stay.
        masked = _hide(region, r"\((?!\d{1,2}\))[^()]{0,220}\)")
        options.append(_distinct(_collect(region, masked, opening.end())))
        if len(options) > 12:
            break

    if not any(len(names) >= 2 for names in options):
        # No introduction at all: two names with a defined role at the start of the document.
        head = text[:1500]
        starts = re.finditer(r"(?:^|\n)\s*(?=[A-Z])", head)
        for start in starts:
            region = head[start.end() :]
            options.append(_distinct(_collect(region, _hide(region, r"\([^()]{0,220}\)"), start.end(), need_role=True)))
            if len(options[-1]) >= 2:
                break

    usable = [names for names in options if len(names) >= 2]
    if not usable:
        return []
    # Defined roles mark the real introduction, against a mention of someone else's agreement.
    return max(usable, key=lambda names: (sum(item.defined_role for item in names) >= 2, len(names)))
