"""Runs the right extractor and turns candidates into storable field results."""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.models.enums import DocumentType
from app.services.extraction import contract, generic, insurance_claim, invoice, purchase_order, receipt
from app.services.extraction.finders import Candidate, Context
from app.services.extraction.parsers import as_number
from app.services.extraction.schema import schema_for

EXTRACTORS: dict[DocumentType, Callable[[Context], dict[str, Candidate | None]]] = {
    DocumentType.INVOICE: invoice.extract,
    DocumentType.RECEIPT: receipt.extract,
    DocumentType.PURCHASE_ORDER: purchase_order.extract,
    DocumentType.CONTRACT: contract.extract,
    DocumentType.INSURANCE_CLAIM: insurance_claim.extract,
    DocumentType.OTHER: generic.extract,
}


@dataclass
class FieldResult:
    """One field, found or not. A missing field has no value and no confidence."""

    name: str
    value: Any = None
    confidence: float | None = None
    factors: list[dict] | None = None
    method: str | None = None
    page: int | None = None
    evidence: str | None = None
    boxes: list[dict] | None = None


def to_result(name: str, candidate: Candidate | None, ctx: Context) -> FieldResult:
    if candidate is None:
        return FieldResult(name)
    value = as_number(candidate.value) if isinstance(candidate.value, Decimal) else candidate.value
    return FieldResult(
        name=name,
        value=value,
        confidence=candidate.score,
        factors=candidate.confidence.as_list(),
        method=candidate.method,
        page=candidate.page,
        evidence=candidate.evidence[:2000],
        boxes=candidate.boxes(ctx.content),
    )


def extract_fields(document_type: DocumentType, ctx: Context) -> list[FieldResult]:
    found = EXTRACTORS[document_type](ctx)
    return [to_result(spec.name, found.get(spec.name), ctx) for spec in schema_for(document_type).fields]


def overall_confidence(document_type: str, fields: list[FieldResult]) -> float | None:
    """Average over what was found, where a missing required field counts as zero."""
    required = set(schema_for(document_type).required)
    weighted = total = 0.0
    for item in fields:
        weight = 2.0 if item.name in required else 1.0
        if item.value is None:
            if item.name in required:
                total += weight
            continue
        weighted += weight * (item.confidence or 0.0)
        total += weight
    return round(weighted / total, 3) if total else None
