"""A single geometric model of a document, whatever the text came from.

Native PDF text and OCR both produce ``Word`` boxes. Those are grouped into
visual rows (``Line``) and, within a row, into runs separated by wide gaps
(``Segment``). A segment is roughly "one table cell" or "one label": that is the
unit the extractors reason about. Every value can be traced back to the words it
came from, which is what makes evidence highlighting possible.
"""

import itertools
import re
import statistics
import unicodedata
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

_ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
_LATIN = re.compile(r"[A-Za-z\u00c0-\u024f]")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\ufeff\u0640"))

Box = tuple[float, float, float, float]


def normalize_token(text: str) -> str:
    """Fold presentation forms, Arabic digits and exotic spaces; keep the visible text."""
    text = unicodedata.normalize("NFKC", text).translate(_INVISIBLE).translate(_ARABIC_DIGITS)
    return text.replace("\u00a0", " ").replace("\u202f", " ").replace("\u2019", "'").strip()


def is_rtl(text: str) -> bool:
    arabic = len(_ARABIC.findall(text))
    return arabic > 0 and arabic >= len(_LATIN.findall(text))


@dataclass(slots=True)
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    page: int
    # Engine confidence 0..1 for OCR words. None for native text, which is exact.
    confidence: float | None = None

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def y_center(self) -> float:
        return (self.y0 + self.y1) / 2


def union_box(words: Iterable[Word]) -> Box:
    words = list(words)
    return min(w.x0 for w in words), min(w.y0 for w in words), max(w.x1 for w in words), max(w.y1 for w in words)


class TextSpan:
    """Words joined into a string that remembers which word produced which characters."""

    __slots__ = ("_starts", "text", "words")

    def __init__(self, words: Sequence[Word], separators: Sequence[str] | None = None) -> None:
        self.words = list(words)
        self._starts: list[int] = []
        parts: list[str] = []
        length = 0
        for index, word in enumerate(self.words):
            separator = "" if index == 0 else (separators[index - 1] if separators else " ")
            parts.append(separator)
            length += len(separator)
            self._starts.append(length)
            parts.append(word.text)
            length += len(word.text)
        self.text = "".join(parts)

    def words_between(self, start: int, end: int) -> list[Word]:
        if not self.words or end <= start:
            return []
        first = max(0, bisect_right(self._starts, start) - 1)
        if self._starts[first] + len(self.words[first].text) <= start:
            first += 1
        last = bisect_right(self._starts, end - 1)
        return self.words[first:last]


@dataclass(slots=True)
class Segment:
    span: TextSpan
    box: Box
    rtl: bool = False

    @property
    def text(self) -> str:
        return self.span.text

    @property
    def words(self) -> list[Word]:
        return self.span.words

    @classmethod
    def from_words(cls, words: list[Word]) -> "Segment":
        rtl = is_rtl(" ".join(w.text for w in words))
        ordered = sorted(words, key=lambda w: w.x0, reverse=rtl)
        return cls(TextSpan(_restore_ltr_runs(ordered) if rtl else ordered), union_box(words), rtl)


def _restore_ltr_runs(words: list[Word]) -> list[Word]:
    """Inside right-to-left text, numbers and Latin words still read left to right."""
    result: list[Word] = []
    run: list[Word] = []
    for word in words:
        if _ARABIC.search(word.text):
            result.extend(reversed(run))
            run = []
            result.append(word)
        else:
            run.append(word)
    result.extend(reversed(run))
    return result


@dataclass(slots=True)
class Line:
    page: int
    index: int
    segments: list[Segment]
    box: Box
    height: float

    @property
    def text(self) -> str:
        ordered = self.segments
        if sum(s.rtl for s in ordered) * 2 > len(ordered):
            ordered = list(reversed(ordered))
        return "   ".join(s.text for s in ordered)

    @property
    def words(self) -> list[Word]:
        return [w for s in self.segments for w in s.words]


@dataclass(slots=True)
class Page:
    number: int
    width: float
    height: float
    lines: list[Line]
    method: str
    ocr_confidence: float | None = None
    corrected_image: bool = False

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    @property
    def word_count(self) -> int:
        return sum(len(line.words) for line in self.lines)

    @property
    def median_height(self) -> float:
        heights = [w.height for line in self.lines for w in line.words]
        return statistics.median(heights) if heights else 10.0


@dataclass
class DocumentContent:
    pages: list[Page]
    language: str | None = None
    warnings: list[dict] = field(default_factory=list)
    _flow: TextSpan | None = None

    @property
    def lines(self) -> list[Line]:
        return [line for page in self.pages for line in page.lines]

    @property
    def text(self) -> str:
        return "\n\n".join(page.text for page in self.pages)

    @property
    def word_count(self) -> int:
        return sum(page.word_count for page in self.pages)

    @property
    def uses_ocr(self) -> bool:
        return any(page.method == "ocr" for page in self.pages)

    @property
    def flow(self) -> TextSpan:
        """The document as running text, for patterns that cross line breaks."""
        if self._flow is None:
            words: list[Word] = []
            separators: list[str] = []
            previous: Line | None = None
            for line in self.lines:
                joint = "\n\n" if previous is None or self._ends_paragraph(previous, line) else "\n"
                for position, word in enumerate(line.words):
                    if words:
                        separators.append(joint if position == 0 else " ")
                    words.append(word)
                previous = line
            self._flow = TextSpan(words, separators)
        return self._flow

    def _ends_paragraph(self, line: "Line", following: "Line") -> bool:
        """A line that stops well short of the margin, or is followed by a gap, ends a paragraph."""
        if line.page != following.page:
            return False
        page = self.page(line.page)
        if following.box[1] - line.box[3] > 0.9 * page.median_height:
            return True
        left = min(ln.box[0] for ln in page.lines)
        right = max(ln.box[2] for ln in page.lines)
        return line.box[2] < left + 0.7 * (right - left)

    def page(self, number: int) -> Page:
        return self.pages[number - 1]


def build_lines(words: list[Word], page_number: int, *, ocr: bool) -> list[Line]:
    """Group words into visual rows, then split rows wherever a gap is too wide to be a space."""
    if not words:
        return []
    median = statistics.median(w.height for w in words) or 1.0
    rows: list[list[Word]] = []
    centers: list[float] = []
    heights: list[float] = []
    for word in sorted(words, key=lambda w: (w.y_center, w.x0)):
        best, best_distance = None, None
        # Only the last few rows can be close enough to matter.
        for i in range(max(0, len(rows) - 4), len(rows)):
            distance = abs(centers[i] - word.y_center)
            tolerance = 0.5 * min(max(heights[i], median * 0.6), max(word.height, median * 0.6))
            if distance <= tolerance and (best_distance is None or distance < best_distance):
                best, best_distance = i, distance
        if best is None:
            rows.append([word])
            centers.append(word.y_center)
            heights.append(word.height)
        else:
            row = rows[best]
            row.append(word)
            centers[best] += (word.y_center - centers[best]) / len(row)
            heights[best] = max(heights[best], word.height)

    order = sorted(range(len(rows)), key=lambda i: centers[i])
    lines: list[Line] = []
    for index, i in enumerate(order):
        row = sorted(rows[i], key=lambda w: w.x0)
        # OCR boxes hug the ink while PDF boxes include the line's leading, so the
        # same visual gap is a larger multiple of an OCR box height.
        row_height = statistics.median(w.height for w in row)
        gap_limit = (1.55 if ocr else 0.95) * max(row_height, median * 0.7)
        groups: list[list[Word]] = [[row[0]]]
        for previous, word in itertools.pairwise(row):
            if word.x0 - previous.x1 > gap_limit:
                groups.append([word])
            else:
                groups[-1].append(word)
        lines.append(
            Line(
                page=page_number,
                index=index,
                segments=[Segment.from_words(group) for group in groups],
                box=union_box(row),
                height=max(w.height for w in row),
            )
        )
    return lines


def evidence_boxes(words: Iterable[Word], content: DocumentContent, role: str = "value") -> list[dict]:
    """Merge words into one box per row, as fractions of the page, ready for the viewer."""
    boxes: list[dict] = []
    current: list[Word] = []

    def flush() -> None:
        if not current:
            return
        page = content.page(current[0].page)
        x0, y0, x1, y1 = union_box(current)
        boxes.append(
            {
                "page": page.number,
                "x": round(max(0.0, x0 / page.width), 5),
                "y": round(max(0.0, y0 / page.height), 5),
                "w": round(min(1.0, (x1 - x0) / page.width), 5),
                "h": round(min(1.0, (y1 - y0) / page.height), 5),
                "role": role,
            }
        )

    for word in words:
        if current:
            last = current[-1]
            same_row = last.page == word.page and abs(last.y_center - word.y_center) < 0.6 * max(
                last.height, word.height
            )
            if not same_row:
                flush()
                current = []
        current.append(word)
    flush()
    return boxes
