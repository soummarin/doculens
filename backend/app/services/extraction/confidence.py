"""Transparent confidence estimates.

A score starts from *how* a value was found and moves up or down with evidence
that can be named: the label was specific, the arithmetic agrees, several values
compete, OCR was unsure. Each step is stored with the field, so the interface can
show why a score is what it is.

These are heuristics. They rank values by how much checking they deserve. They are
not calibrated probabilities and the product says so wherever they appear.
"""

from dataclasses import dataclass, field

FLOOR, CEILING = 0.05, 0.98

# Where each extraction method starts, before any other evidence.
METHOD_BASE: dict[str, tuple[float, str]] = {
    "label_inline": (0.82, "Found on the same line as its label"),
    "label_beside": (0.80, "Found directly beside its label"),
    "label_below": (0.74, "Found directly below its label"),
    "labelled_block": (0.74, "Found in the block of text under its label"),
    "table": (0.76, "Read from a table with recognised column headings"),
    "receipt_lines": (0.66, "Read from lines that end in a price"),
    "sentence_pattern": (0.72, "Matched a standard phrase in the text"),
    "clause_heading": (0.72, "Read from a numbered or titled clause"),
    "text_pattern": (0.58, "Matched a typical format, without a label"),
    "page_position": (0.46, "Inferred from its position and size on the page"),
    "currency_symbol": (0.78, "Read from a currency code or symbol next to an amount"),
    "local_model": (0.45, "Suggested by the local language model and found in the text"),
}


@dataclass
class Factor:
    code: str
    label: str
    effect: float

    def as_dict(self) -> dict:
        return {"code": self.code, "label": self.label, "effect": round(self.effect, 3)}


@dataclass
class Confidence:
    factors: list[Factor] = field(default_factory=list)

    @classmethod
    def from_method(cls, method: str) -> "Confidence":
        base, label = METHOD_BASE[method]
        return cls([Factor(method, label, base)])

    def add(self, code: str, label: str, effect: float) -> "Confidence":
        if all(existing.code != code for existing in self.factors):
            self.factors.append(Factor(code, label, effect))
        return self

    @property
    def raw(self) -> float:
        return sum(factor.effect for factor in self.factors)

    @property
    def score(self) -> float:
        return round(min(CEILING, max(FLOOR, self.raw)), 3)

    def apply_ocr(self, word_confidences: list[float]) -> "Confidence":
        """Scale by how sure OCR was about the exact words behind the value."""
        if word_confidences:
            average = sum(word_confidences) / len(word_confidences)
            weakest = min(word_confidences)
            quality = 0.6 * average + 0.4 * weakest
            penalty = min(CEILING, self.raw) * (quality - 1.0)
            if penalty < -0.005:
                self.add(
                    "ocr_quality", f"OCR read these words with {round(average * 100)}% certainty on average", penalty
                )
        return self

    def as_list(self) -> list[dict]:
        return [factor.as_dict() for factor in self.factors]


# Adjustments used by the extractors. Kept together so the whole model can be read in one place.
SPECIFIC_LABEL = ("specific_label", "The label names this field exactly", 0.06)
GENERIC_LABEL = ("generic_label", "The label is generic and could mean something else", -0.10)
VALID_FORMAT = ("valid_format", "The value has the expected format", 0.06)
ARITHMETIC_AGREES = ("arithmetic_agrees", "The amounts on the document add up", 0.08)
ARITHMETIC_CONFLICT = ("arithmetic_conflict", "The amounts on the document do not add up", -0.15)
REPEATED = ("repeated", "The same value appears more than once", 0.04)
COMPETING = ("competing_values", "Other values on the document match the same label", -0.12)
AMBIGUOUS_DATE = ("ambiguous_date", "The day and month could be swapped", -0.15)
DOTS_GROUP = ("dots_group", "Dots were read as thousands separators, as in every price here", -0.06)
DOTS_GROUP_WEAK = ("dots_group", "The dot was read as a thousands separator, but few prices confirm it", -0.16)
AMBIGUOUS_CURRENCY = ("ambiguous_currency", "The symbol $ is used by several currencies", -0.18)
