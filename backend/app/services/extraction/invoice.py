"""Invoice fields."""

import re

from app.services.extraction import confidence as c
from app.services.extraction.finders import (
    PLAIN_DATE,
    Candidate,
    Context,
    amount_parser,
    best,
    date_parser,
    find_currency_candidate,
    find_labelled,
    find_letterhead,
    find_party,
    find_tax_lines,
    from_flow,
    identifier_parser,
    labels,
    reconcile_totals,
    text_parser,
)
from app.services.extraction.tables import find_line_items, items_total

NUMBER = labels(
    specific=[
        r"(?:tax |sales )?invoice\s*(?:number|num\.?|no\.?|n°|#|id|ref(?:erence)?)",
        r"(?:n°|numéro|no\.?|réf(?:érence)?\.?)\s*(?:de\s*(?:la\s*)?)?facture|facture\s*(?:n\s?[°ºo]\.?|numéro|no\.?|#)",
        r"رقم\s*الفاتورة|فاتورة\s*رقم",
        r"credit\s*note\s*(?:number|no\.?|#)?|avoir(?:\s*(?:n\s?[°ºo]\.?|numéro))?",
    ],
    normal=[r"invoice|facture(?!\s*(?:liée|d'origine|associée))"],
    generic=[r"(?:document|reference|bill)\s*(?:number|no\.?|#)|numéro|référence"],
)
DATE = labels(
    specific=[
        r"invoice\s*date|date\s*of\s*(?:invoice|issue)|issue\s*date|date\s*issued|issued(?: on)?|billing date",
        r"date\s*(?:de\s*(?:la\s*)?)?(?:facture|facturation|d'émission)|date\s*d'émission|émise? le",
        r"تاريخ\s*(?:الفاتورة|الإصدار|الاصدار)",
    ],
    generic=[PLAIN_DATE, r"le|التاريخ"],
)
DUE = labels(
    specific=[
        r"(?:payment\s*)?due\s*(?:date|by|on)|payment\s*due|date\s*due|payable\s*by|pay\s*by",
        r"date\s*(?:limite\s*(?:de\s*)?(?:paiement|règlement)|d'échéance)|échéance|à\s*payer\s*avant",
        r"تاريخ\s*(?:الاستحقاق|الإستحقاق|السداد)",
    ],
)
TERMS = labels(
    specific=[
        r"(?:payment|credit)\s*terms?(?:\s*(?:and|&)\s*conditions)?|terms\s*of\s*payment",
        r"conditions?\s*(?:de\s*)?(?:paiement|règlement)|modalités?\s*de\s*(?:paiement|règlement)",
        r"شروط\s*الدفع",
    ],
    normal=[r"terms"],
)
STATUS = labels(
    specific=[r"payment\s*status|invoice\s*status|statut\s*(?:du\s*)?paiement|حالة\s*الدفع"], generic=[r"status|statut"]
)
VENDOR = labels(
    specific=[
        r"vendor|seller|supplier|sold\s*by|bill(?:ed)?\s*from|issued\s*by|remit\s*(?:payment\s*)?to|payable\s*to",
        r"vendeur|fournisseur|émetteur|émis\s*par",
        r"المورد|البائع",
    ],
    normal=[r"de la part de"],
    alone=[r"from"],
)
CUSTOMER = labels(
    specific=[
        r"bill(?:ed)?\s*to|invoice(?:d)?\s*to|sold\s*to|customer(?:\s*name)?|client(?:\s*name)?|buyer(?:\s*name)?",
        r"facturée?\s*à|facture\s*à(?=\s*(?::|$))|adresse\s*de\s*facturation|destinataire|acheteur",
        r"العميل|الزبون|فاتورة\s*إلى|المشتري",
    ],
    normal=[r"attention|attn\.?"],
    alone=[r"to|doit"],
)
# Used only when nothing says who is billed.
DELIVERY = labels(specific=[r"ship(?:ped)?\s*to|deliver(?:ed)?\s*to|adresse\s*de\s*livraison|livré?e?\s*à"])
TAX_ID = labels(
    specific=[
        r"(?:tax|vat|gst|hst|abn|ein)\s*(?:id(?:entification)?|reg(?:istration)?)?\s*(?:number|no\.?|#|id)|tax\s*id|ein|vat\s*reg\.?",
        r"n\s?[°ºo]\.?\s*(?:de\s*)?tva(?:\s*intra\w*)?|tva\s*intra\w*|numéro\s*(?:de\s*)?tva|matricule\s*fiscal|nif",
        r"الرقم\s*الضريبي|الرقم\s*الجبائي|رقم\s*التسجيل(?:\s*الضريبي)?|gstin|tva(?=\s*:\s*[A-Z]{2})",
    ],
)
CURRENCY = labels(specific=[r"currency|devise|monnaie|العملة"])
SUBTOTAL = labels(
    specific=[
        r"sub\s?-?\s?(?:total|ttl)|net\s*(?:amount|amt|total)|total\s*(?:before|without|excl\w*\.?|net\s*of)\s*(?:tax|vat)",
        r"sous[- ]total(?:\s*ht)?|total\s*(?:h\.?t\.?|hors\s*taxes?)|montant\s*(?:total\s*)?h\.?t\.?",
        r"المجموع\s*الفرعي|المجموع\s*قبل\s*الضريبة",
    ],
)
TAX = labels(
    specific=[
        r"(?:sales\s*|total\s*)?(?:tax|vat|gst|hst|pst|qst)(?:\s*(?:amount|amt))?(?!\s*(?:id|no|number|reg|#|invoice))",
        r"(?:montant\s*|total\s*)?t\.?v\.?a\.?(?!\s*(?:intra|n°))|(?:total\s*(?:des\s*)?)?taxes?",
        # Restaurant tax on Indonesian receipts, which otherwise use English labels.
        r"pb\s?1|pajak",
        r"(?:مبلغ\s*|قيمة\s*)?ضريبة\s*القيمة\s*المضافة|(?:ال)?ضريبة",
    ],
)
_NOT_TOTAL = r"(?!\s*(?:h\.?t|hors|tax|vat|gst|before|excl|net|qty|quantity|items|hours|discount|sav|tva|paid|pages|in\s*(?:words|letters)|tender\w*|without|savings?|saved|received|points|units|red\b))"
TOTAL = labels(
    specific=[
        r"(?:grand|invoice|order)\s*total|due\s*amount|total\s*(?:amount\s*)?(?:due|payable|owing)|amount\s*(?:due|payable)|balance\s*due|"
        r"total\s*(?:incl\w*\.?|including|inc\.?)\s*(?:tax|vat|gst)",
        r"total\s*(?:t\.?t\.?c\.?|toutes\s*taxes\s*comprises|général)|net\s*à\s*payer|montant\s*(?:total\s*)?(?:t\.?t\.?c\.?|dû)|reste\s*à\s*payer",
        r"(?:المبلغ|المجموع)\s*(?:الإجمالي|الاجمالي|الكلي|المستحق)",
    ],
    normal=[rf"total(?:\s*amount)?{_NOT_TOTAL}", r"الإجمالي|الاجمالي", r"المجموع(?!\s*(?:الفرعي|قبل))"],
)

DISCOUNT = labels(
    specific=[r"(?:total\s*)?discounts?(?!\s*%?\s*(?:code|card))|less\s*discount|remise|rabais|ristourne|(?:ال)?خصم"]
)
CHARGES = labels(
    specific=[
        r"shipping(?:\s*(?:and|&)\s*handling)?(?!\s*(?:address|to|date|method))|freight|postage|handling|delivery\s*(?:fee|charge)s?",
        r"service\s*(?:charge|fee)s?|svc\s*chg|gratuity|frais\s*de\s*(?:port|livraison)|(?:رسوم\s*)?(?:ال)?(?:خدمة|توصيل)",
    ]
)

_TERMS_TEXT = re.compile(
    r"\bnet\s?\d{1,3}(?:\s*days)?\b|\b(?:due|payable)\s+(?:up)?on\s+receipt\b|\b(?:due|payable|payment)\s+within\s+\d{1,3}\s+days\b|"
    r"\b\d{1,3}\s*jours(?:\s*(?:nets?|fin\s+de\s+mois))?\b|\bpaiement\s+(?:comptant|à\s+réception)\b",
    re.IGNORECASE,
)
_STATUS_WORDS = {
    r"paid(?:\s+in\s+full)?|payée?|acquittée?|réglée?|مدفوعة?": "Paid",
    r"unpaid|not\s+paid|impayée?|غير\s+مدفوعة?": "Unpaid",
    r"partially\s+paid|partial(?:ly)?|partiellement\s+(?:payée?|réglée?)": "Partially paid",
    r"overdue|past\s+due|en\s+retard": "Overdue",
}
_EU_VAT = re.compile(
    r"\b(?:FR ?[A-Z0-9]{2}(?: ?\d{3}){3}|DE ?\d{9}|GB ?\d{3} ?\d{4} ?\d{2}|IT ?\d{11}|ES ?[A-Z]\d{7}[A-Z0-9]|BE ?0\d{9}|NL ?\d{9}B\d{2}|IE ?\d[A-Z0-9]\d{5}[A-Z]{1,2})\b"
)


def parse_status(text: str):
    stripped = text.strip(" :.-")
    for pattern, value in _STATUS_WORDS.items():
        match = re.fullmatch(pattern, stripped, re.IGNORECASE)
        if match:
            start = text.index(stripped)
            return value, start, start + len(stripped), [c.VALID_FORMAT]
    return None


def find_payment_status(ctx: Context) -> Candidate | None:
    labelled = best(find_labelled(ctx, STATUS, parse_status))
    if labelled:
        return labelled
    # A stamp: the word stands alone in its own cell.
    for line in ctx.content.lines:
        for segment in line.segments:
            parsed = parse_status(segment.text)
            if parsed and len(segment.words) <= 3:
                confidence = c.Confidence.from_method("text_pattern")
                confidence.add("stands_alone", "The word stands alone, like a stamp", 0.12)
                return Candidate(parsed[0], confidence, "text_pattern", segment.words, segment.text).finish()
    return None


def find_payment_terms(ctx: Context) -> Candidate | None:
    labelled = best(find_labelled(ctx, TERMS, text_parser(maximum=160)))
    if labelled:
        return labelled
    match = _TERMS_TEXT.search(ctx.content.flow.text)
    return (
        from_flow(ctx, match.start(), match.end(), " ".join(match.group().split()), "text_pattern") if match else None
    )


_OF_THE_CUSTOMER = re.compile(r"client|customer|buyer|acheteur|العميل|المشتري", re.IGNORECASE)


def _tax_number(text: str):
    """A European number has a known shape. Otherwise read up to a dash that starts another number."""
    known = _EU_VAT.match(text, len(text) - len(text.lstrip(" :#")))
    if known:
        return " ".join(known.group().split()), known.start(), known.end(), [c.VALID_FORMAT]
    return identifier_parser(allow_spaces=True, minimum=5)(re.split(r"\s[-–—|]\s", text, maxsplit=1)[0])


def find_tax_id(ctx: Context) -> Candidate | None:
    """The issuer's tax number. The customer's is often printed too, and is not what this field holds."""
    found = find_labelled(ctx, TAX_ID, _tax_number)
    found = [
        item
        for item in found
        if sum(ch.isdigit() for ch in item.value) >= 5 and not _OF_THE_CUSTOMER.search(item.evidence)
    ]
    if found:
        return best(found)
    text = ctx.content.flow.text
    for match in _EU_VAT.finditer(text):
        if not _OF_THE_CUSTOMER.search(text[max(0, match.start() - 30) : match.start()]):
            value = " ".join(match.group().split())
            return from_flow(ctx, match.start(), match.end(), value, "text_pattern", [c.VALID_FORMAT])
    return None


def find_totals(ctx: Context) -> dict[str, Candidate | None]:
    parse = amount_parser(ctx)
    found = reconcile_totals(
        find_labelled(ctx, SUBTOTAL, parse),
        find_tax_lines(ctx, TAX, parse),
        find_labelled(ctx, TOTAL, parse),
        find_labelled(ctx, DISCOUNT, parse),
        find_labelled(ctx, CHARGES, parse),
    )
    return {
        "subtotal": found.subtotal,
        "discount": found.discount,
        "other_charges": found.charges,
        "tax_amount": found.tax,
        "total_amount": found.total,
    }


def support_with_items(items: Candidate | None, *amounts: Candidate | None) -> None:
    """Line items that sum to the subtotal or total are strong, independent evidence."""
    expected = items_total(items)
    if items is None or expected is None:
        return
    for amount in amounts:
        if amount is not None and abs(amount.value - expected) <= 1 / 50:
            note = ("items_agree", "The line items add up to this amount", 0.06)
            amount.confidence.add(*note)
            items.confidence.add("items_agree", "The rows add up to an amount printed on the document", 0.06)
            return


def find_customer(ctx: Context) -> tuple[Candidate | None, Candidate | None]:
    name, address = find_party(ctx, CUSTOMER)
    if name is None:
        name, address = find_party(ctx, DELIVERY)
        if name is not None:
            name.confidence.add("delivery_only", "Only the delivery address names this party", -0.18)
    return name, address


def extract(ctx: Context) -> dict[str, Candidate | None]:
    fields: dict[str, Candidate | None] = {}
    fields["invoice_number"] = best(find_labelled(ctx, NUMBER, identifier_parser()))
    fields["invoice_date"] = best(find_labelled(ctx, DATE, date_parser(ctx)))
    fields["due_date"] = best(find_labelled(ctx, DUE, date_parser(ctx)))
    fields["payment_terms"] = find_payment_terms(ctx)
    fields["payment_status"] = find_payment_status(ctx)
    fields["customer_name"], fields["customer_address"] = find_customer(ctx)
    vendor, vendor_address = find_party(ctx, VENDOR)
    if vendor is None:
        customer = fields["customer_name"]
        vendor, vendor_address = find_letterhead(ctx, exclude=[customer.value] if customer else [])
    fields["vendor_name"], fields["vendor_address"] = vendor, vendor_address
    fields["tax_id"] = find_tax_id(ctx)
    fields.update(find_totals(ctx))
    fields["line_items"] = find_line_items(ctx)
    support_with_items(fields["line_items"], fields["subtotal"], fields["total_amount"])
    fields["currency"] = find_currency_candidate(ctx, fields["total_amount"], CURRENCY)
    return fields
