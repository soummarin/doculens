"""Purchase order fields."""

from app.services.extraction.finders import (
    PLAIN_DATE,
    Candidate,
    Context,
    best,
    date_parser,
    find_currency_candidate,
    find_labelled,
    find_letterhead,
    find_party,
    identifier_parser,
    labels,
)
from app.services.extraction.invoice import CURRENCY, find_totals, support_with_items
from app.services.extraction.tables import find_line_items

NUMBER = labels(
    specific=[
        r"(?:purchase\s*order|p\.?o\.?|order)\s*(?:number|num\.?|no\.?|n°|#|id)",
        r"(?:bon\s*de\s*)?commande\s*(?:n\s?[°ºo]\.?|numéro|no\.?|#)|(?:n°|numéro)\s*(?:de\s*)?(?:bon\s*de\s*)?commande",
        r"رقم\s*(?:أمر\s*الشراء|الطلب|طلب\s*الشراء)",
    ],
    normal=[r"purchase\s*order|bon\s*de\s*commande|p\.?o\.?"],
)
ISSUED = labels(
    specific=[
        r"(?:issue|order|p\.?o\.?)\s*date|date\s*(?:of\s*)?(?:issue|order|issued)|date\s*de\s*(?:la\s*)?commande|تاريخ\s*(?:الطلب|الإصدار)"
    ],
    generic=[PLAIN_DATE, r"التاريخ"],
)
DELIVERY = labels(
    specific=[
        r"(?:requested\s*|expected\s*|required\s*)?(?:delivery|ship(?:ping)?|arrival)\s*(?:date|by)|deliver\s*by|required\s*by|date\s*de\s*livraison|livraison\s*(?:prévue|souhaitée)(?:\s*le)?|تاريخ\s*التسليم"
    ],
)
BUYER = labels(
    specific=[r"buyer(?:\s*name)?|purchaser|ordered\s*by|bill\s*to|acheteur|client|commandé\s*par|المشتري"],
    normal=[r"company|from|customer(?:\s*name)?|ship\s*to"],
)
SUPPLIER = labels(
    specific=[r"supplier|vendor|seller|fournisseur|vendeur|المورد|البائع"],
    normal=[r"to|à l'attention de"],
)


def extract(ctx: Context) -> dict[str, Candidate | None]:
    fields: dict[str, Candidate | None] = {}
    fields["po_number"] = best(find_labelled(ctx, NUMBER, identifier_parser()))
    fields["issue_date"] = best(find_labelled(ctx, ISSUED, date_parser(ctx)))
    fields["delivery_date"] = best(find_labelled(ctx, DELIVERY, date_parser(ctx)))
    fields["supplier"], fields["supplier_address"] = find_party(ctx, SUPPLIER)
    buyer, address = find_party(ctx, BUYER)
    if buyer is None:
        # An order is usually printed on the buyer's own letterhead.
        supplier = fields["supplier"]
        buyer, address = find_letterhead(ctx, exclude=[supplier.value] if supplier else [])
    fields["buyer"], fields["buyer_address"] = buyer, address
    totals = find_totals(ctx)
    fields["total_amount"] = totals["total_amount"]
    fields["line_items"] = find_line_items(ctx)
    support_with_items(fields["line_items"], totals["subtotal"], totals["total_amount"])
    fields["currency"] = find_currency_candidate(ctx, fields["total_amount"], CURRENCY)
    return fields
