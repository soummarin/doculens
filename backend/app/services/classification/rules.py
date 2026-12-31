"""Rule-based document classification.

Each type has weighted cues. A cue in the title area, in large text, counts more
than the same words in a footer. The matched cues are stored with the document,
so a reviewer can see why it was filed the way it was.
"""

import re
from dataclasses import dataclass

from app.models.enums import DocumentType
from app.services.layout import DocumentContent

T = DocumentType


@dataclass(frozen=True)
class Cue:
    type: DocumentType
    label: str
    pattern: re.Pattern[str]
    weight: float
    title_bonus: float = 0.0


def _cue(kind: DocumentType, label: str, pattern: str, weight: float, title_bonus: float = 0.0) -> Cue:
    return Cue(kind, label, re.compile(rf"(?<![^\W\d_])(?:{pattern})(?![^\W\d_])", re.IGNORECASE), weight, title_bonus)


CUES: list[Cue] = [
    _cue(T.INVOICE, "the word “invoice”", r"(?:tax |sales |commercial )?invoice|facture|فاتورة", 2.0, 3.5),
    _cue(
        T.INVOICE,
        "an invoice number",
        r"invoice\s*(?:number|no\.?|#)|facture\s*n\s?[°º]|(?:n°|numéro) de facture|رقم الفاتورة",
        2.5,
    ),
    _cue(T.INVOICE, "a billing address", r"bill(?:ed)? to|invoice to|facturé à", 1.5),
    _cue(T.INVOICE, "a due date", r"due date|payment due|amount due|date d'échéance|net à payer|تاريخ الاستحقاق", 1.5),
    _cue(T.INVOICE, "payment terms", r"payment terms|net \d{2}|conditions de paiement", 1.0),
    _cue(T.INVOICE, "a VAT number", r"vat (?:no|number|reg)|n° (?:de )?tva|tva intra\w*", 0.5),
    _cue(T.RECEIPT, "the word “receipt”", r"(?:sales )?receipt|reçu|ticket de caisse|إيصال", 2.5, 2.5),
    _cue(T.RECEIPT, "a receipt number", r"receipt\s*(?:number|no\.?|#)|ticket n°|رقم الإيصال", 1.5),
    _cue(
        T.RECEIPT,
        "card or cash payment",
        r"visa|mastercard|amex|cash|change due|tendered|card ending|carte bancaire|espèces",
        1.8,
    ),
    _cue(
        T.RECEIPT,
        "a thank-you line",
        r"thank you for (?:your|shopping|visiting)[\w ]{0,20}|merci de votre visite|شكرا لزيارتكم",
        1.5,
    ),
    _cue(T.RECEIPT, "a till or cashier", r"cashier|till|register|terminal|served by|caissier|كاشير", 1.2),
    _cue(
        T.RECEIPT,
        "money received and change given",
        r"change\s*(?:due)?\s*:?\s*(?:[A-Z]{2,3}\s*)?-?\d[\d.,]*|monnaie\s*(?:rendue|à rendre)|rendu\s*:?\s*\d|الباق[يى]",
        2.0,
    ),
    _cue(
        T.RECEIPT,
        "a till transaction number",
        r"(?:check|slip|trans(?:action)?|ticket|chk)\s*(?:no\.?|number)?\s*[#:]\s*\w*\d",
        1.2,
    ),
    _cue(
        T.RECEIPT,
        "an order that was placed and paid",
        r"thank you for (?:ordering|your order|your purchase)|cash on delivery|merci (?:pour|de) votre (?:commande|achat)",
        3.0,
    ),
    _cue(
        T.RECEIPT,
        "the words “simplified tax invoice”, the legal name of a till receipt",
        r"simplified tax invoice|facture simplifiée|فاتورة ضريبية مبسطة",
        6.0,
    ),
    _cue(T.PURCHASE_ORDER, "the words “purchase order”", r"purchase orders?|bons? de commande|أمر شراء", 3.0, 3.5),
    _cue(T.PURCHASE_ORDER, "a PO number", r"p\.?o\.?\s*(?:number|no\.?|#)|numéro de commande", 2.0),
    _cue(T.PURCHASE_ORDER, "an order number", r"order number", 1.0),
    _cue(T.PURCHASE_ORDER, "a supplier and a buyer", r"supplier|buyer|acheteur|fournisseur", 1.0),
    _cue(T.PURCHASE_ORDER, "a delivery date", r"delivery date|deliver(?:y)? (?:by|to)|ship to|date de livraison", 1.2),
    _cue(
        T.CONTRACT, "the word “agreement” or “contract”", r"agreement|contract|contrat|convention|عقد|اتفاقية", 1.8, 3.5
    ),
    _cue(
        T.CONTRACT,
        "parties named with “between”",
        r"(?:is )?(?:made|entered into)[\w ,]{0,60}between|by and between|entre les soussignés|conclu entre",
        2.0,
    ),
    _cue(
        T.CONTRACT,
        "an opening such as “This agreement is made”",
        r"this[\w &-]{0,60}?agreement(?:\s*\([^)]{1,40}\))?,?\s*(?:is\s+(?:hereby\s+)?(?:made|entered|effective|dated)|made|dated|entered|may be executed)|"
        r"the parties (?:to|of) this (?:agreement|contract)|the undersigned (?:hereby )?agree",
        3.0,
    ),
    _cue(
        T.CONTRACT,
        "legal clauses",
        r"governing law|confidentiality|termination|force majeure|indemnif\w+|limitation of liability|droit applicable|résiliation",
        1.8,
    ),
    _cue(
        T.CONTRACT,
        "contract wording",
        r"hereinafter|whereas|in witness whereof|either party|the parties agree|ci-après|les parties",
        1.5,
    ),
    _cue(
        T.INSURANCE_CLAIM,
        "the words “claim form”",
        r"claim(?:s)? form|notice of (?:loss|claim)|déclaration de sinistre|نموذج مطالبة",
        3.0,
        3.0,
    ),
    _cue(T.INSURANCE_CLAIM, "a claim number", r"claim\s*(?:number|no\.?|ref\w*)|n° (?:de )?sinistre|رقم المطالبة", 2.0),
    _cue(
        T.INSURANCE_CLAIM, "a policy number", r"policy\s*(?:number|no\.?)|policy\s?holder|n° (?:de )?police|assuré", 1.8
    ),
    _cue(T.INSURANCE_CLAIM, "a date of loss", r"date of (?:loss|incident|accident)|date du sinistre", 1.8),
    _cue(T.INSURANCE_CLAIM, "the word “insurance”", r"insurance|insurer|assurance|تأمين", 1.0, 1.0),
]

MINIMUM_SCORE = 3.0


@dataclass
class Classification:
    type: DocumentType
    confidence: float
    method: str  # "rules", "local_model" or "manual"
    signals: list[dict]
    # True when the rules are unsure enough that a local model may be asked.
    uncertain: bool = False


_SLIP_POINTS = 3.0
_PRICE = re.compile(r"(?:(?<![\d/.-])|(?<=[Rr]p\.))\d{1,3}(?:[., ]?\d{3})*(?:[.,]\d{2,3})?\s*(?:[A-Z]{1,3}|[€£$])?$")
_TOTAL_LINE = re.compile(
    r"(?<!sub)(?<!sub )(?<!sub-)\btotal\b(?!\s+(?:in|ht|hors)\b)|الإجمالي|الاجمالي|المجموع", re.IGNORECASE
)


def _looks_like_a_slip(content: DocumentContent) -> bool:
    """One scanned page with a few prices, a total and no running text: what a till prints."""
    if len(content.pages) != 1 or content.pages[0].method != "ocr" or not 6 <= content.word_count <= 160:
        return False
    lines = [line.text.strip() for line in content.pages[0].lines]
    if any(len(re.findall(r"[^\W\d_]{2,}", text)) > 11 for text in lines):
        return False
    prices = [text for text in lines if _PRICE.search(text)]
    totals = [text for text in prices if _TOTAL_LINE.search(text)]
    return bool(totals) and len(prices) >= 3 and len(prices) >= 0.3 * len(lines)


def classify(content: DocumentContent) -> Classification:
    first = content.pages[0]
    median = first.median_height
    title_text = "\n".join(
        segment.text
        for line in first.lines
        if line.box[1] < 0.35 * first.height
        for segment in line.segments
        # Typewritten documents set titles in capitals instead of larger type.
        if len(segment.text) <= 80
        and (
            max(w.height for w in segment.words) >= 1.18 * median
            or (len(line.segments) == 1 and segment.text.isupper())
        )
    )
    text = content.text
    scores: dict[DocumentType, float] = {}
    signals: dict[DocumentType, list[dict]] = {}
    for cue in CUES:
        count = len(cue.pattern.findall(text))
        if not count:
            continue
        # Repetition helps a little, and never more than half again.
        points = cue.weight * (1 + min(count - 1, 4) * 0.125)
        in_title = bool(cue.title_bonus and cue.pattern.search(title_text))
        points += cue.title_bonus if in_title else 0
        scores[cue.type] = scores.get(cue.type, 0) + points
        label = f"{cue.label} in the title" if in_title else cue.label
        signals.setdefault(cue.type, []).append({"label": label, "points": round(points, 2)})

    if _looks_like_a_slip(content):
        scores[T.RECEIPT] = scores.get(T.RECEIPT, 0) + _SLIP_POINTS
        signals.setdefault(T.RECEIPT, []).append(
            {"label": "a short price list ending in a total", "points": _SLIP_POINTS}
        )

    ranked = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
    if not ranked or ranked[0][1] < MINIMUM_SCORE:
        top = ranked[0][1] if ranked else 0.0
        # Finding nothing is weak evidence, so a model suggestion backed by a quote may replace it.
        return Classification(T.OTHER, round(0.5 - 0.1 * top, 3), "rules", [], uncertain=True)
    winner, score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
    strength = min(1.0, score / 9.0)
    margin = (score - runner_up) / score
    # Being far ahead of the other types says little when there is hardly any evidence at all.
    confidence = min(0.98, 0.3 + 0.38 * strength + 0.34 * margin * min(1.0, score / 6.0))
    found = sorted(signals[winner], key=lambda s: s["points"], reverse=True)
    return Classification(winner, round(confidence, 3), "rules", found, uncertain=confidence < 0.6)
