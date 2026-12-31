"""Receipt fields."""

import re

from app.services.extraction import confidence as c
from app.services.extraction.finders import (
    Candidate,
    Context,
    best,
    date_parser,
    find_currency_candidate,
    find_labelled,
    find_letterhead,
    from_flow,
    identifier_parser,
    labels,
)
from app.services.extraction.invoice import CURRENCY, find_totals, support_with_items
from app.services.extraction.parsers import find_dates
from app.services.extraction.tables import find_line_items, find_receipt_items

NUMBER = labels(
    specific=[
        r"(?:receipt|ticket|transaction|trans|check|sale)\s*(?:number|no\.?|n°|#|id)|reçu\s*(?:n°|no\.?)|ticket\s*n°|(?:n°|numéro)\s*(?:de\s*)?(?:ticket|reçu)|رقم\s*(?:الإيصال|الايصال)"
    ],
    normal=[r"receipt|ticket|order\s*(?:no\.?|#)|reçu"],
)
DATE = labels(specific=[r"(?:transaction\s*|sale\s*)?date(?:\s*/\s*time)?|date\s*(?:de\s*vente)?|التاريخ|تاريخ"])

_METHODS = [
    (r"visa(?:\s+(?:card|debit|credit))?", "Visa"),
    (r"master\s?card", "Mastercard"),
    (r"amex|american express", "American Express"),
    (r"apple\s?pay", "Apple Pay"),
    (r"google\s?pay", "Google Pay"),
    (r"paypal", "PayPal"),
    (r"(?:debit|credit|bank)\s*card|carte\s*(?:bancaire|bleue|de crédit)|\bCB\b|بطاقة", "Card"),
    (r"(?:paid\s*(?:in|by|with)\s*)?cash(?!\s*(?:back|ier))|espèces|نقد[اًي]*", "Cash"),
    (r"chèque|cheque|check\s*#", "Cheque"),
]


def find_payment_method(ctx: Context) -> Candidate | None:
    text = ctx.content.flow.text
    for pattern, name in _METHODS:
        match = re.search(rf"(?<![^\W\d_])(?:{pattern})(?![^\W\d_])", text, re.IGNORECASE)
        if match:
            line = text[
                text.rfind("\n", 0, match.start()) + 1 : (text.find("\n", match.end()) + 1 or len(text) + 1) - 1
            ]
            notes = []
            if re.search(r"paid|payment|pay|tender|payé|règlement|paiement|الدفع", line, re.IGNORECASE):
                notes.append(("payment_context", "The line says how the bill was paid", 0.18))
            return from_flow(ctx, match.start(), match.end(), name, "text_pattern", notes, evidence=line)
    return None


def find_transaction_date(ctx: Context) -> Candidate | None:
    labelled = best(find_labelled(ctx, DATE, date_parser(ctx)))
    if labelled:
        return labelled
    dates = find_dates(ctx.content.flow.text, day_first=ctx.day_first)
    if not dates:
        return None
    first = dates[0]
    notes = [c.VALID_FORMAT]
    if len({d.value for d in dates}) == 1:
        notes.append(("only_date", "It is the only date on the document", 0.10))
    if first.ambiguous and not ctx.date_order_known:
        notes.append(c.AMBIGUOUS_DATE)
    return from_flow(ctx, first.start, first.end, first.value.isoformat(), "text_pattern", notes)


_THANKS = re.compile(
    r"(?:thank you for (?:ordering|shopping|your (?:order|purchase))|merci (?:de|pour) votre (?:commande|achat|visite))\s+"
    r"(?:from|at|with|chez|à|sur)\s+([^\W\d_][\w&'’ -]{2,40}?)(?=[.!,\n]|$)",
    re.IGNORECASE,
)


def find_merchant(ctx: Context) -> Candidate | None:
    """An online order thanks the buyer by the shop's name. Otherwise the name heads the receipt."""
    thanks = _THANKS.search(ctx.content.flow.text)
    if thanks:
        name = " ".join(thanks[1].split())
        notes = [("thanks_line", "The thank-you line names the shop", 0.2)]
        return from_flow(ctx, thanks.start(1), thanks.end(1), name, "text_pattern", notes)
    return find_letterhead(ctx)[0]


def extract(ctx: Context) -> dict[str, Candidate | None]:
    fields: dict[str, Candidate | None] = {}
    fields["merchant"] = find_merchant(ctx)
    fields["receipt_number"] = best(find_labelled(ctx, NUMBER, identifier_parser()))
    fields["transaction_date"] = find_transaction_date(ctx)
    fields["payment_method"] = find_payment_method(ctx)
    fields.update(find_totals(ctx))
    fields["line_items"] = find_line_items(ctx) or find_receipt_items(ctx)
    support_with_items(fields["line_items"], fields["subtotal"], fields["total_amount"])
    fields["currency"] = find_currency_candidate(ctx, fields["total_amount"], CURRENCY)
    return fields
