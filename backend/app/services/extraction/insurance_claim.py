"""Insurance claim form fields."""

from app.services.extraction.confidence import Confidence
from app.services.extraction.finders import (
    PLAIN_DATE,
    Candidate,
    Context,
    amount_parser,
    best,
    collect_block,
    date_parser,
    find_currency_candidate,
    find_label_hits,
    find_labelled,
    find_party,
    identifier_parser,
    labels,
)
from app.services.extraction.invoice import CURRENCY

REFERENCE = labels(
    specific=[
        r"claim\s*(?:reference|ref\.?|number|no\.?|#|id)(?:\s*(?:number|no\.?))?|(?:n°|numéro|référence)\s*(?:de\s*|du\s*)?(?:sinistre|dossier)|رقم\s*المطالبة"
    ],
    generic=[r"(?:our\s*|your\s*)?ref(?:erence)?\.?|dossier"],
)
POLICY = labels(
    specific=[
        r"policy\s*(?:reference|ref\.?|number|no\.?|#|id)|(?:n°|numéro)\s*(?:de\s*)?(?:police|contrat)|police\s*n°|رقم\s*(?:الوثيقة|البوليصة|وثيقة التأمين)"
    ],
    normal=[r"policy"],
)
CLAIMED_ON = labels(
    specific=[
        r"(?:claim|report(?:ed)?|notification|submission)\s*date|date\s*(?:of\s*)?(?:claim|report(?:ed)?|notification|submitted|submission)|date\s*de\s*(?:la\s*)?déclaration|تاريخ\s*المطالبة"
    ],
    generic=[PLAIN_DATE],
)
INSURED = labels(
    specific=[
        r"(?:name\s*of\s*(?:the\s*)?)?(?:policy\s?holder|insured(?:\s*party)?|claimant)(?:'s)?(?:\s*(?:full\s*)?name)?|(?:nom\s*(?:de\s*l')?)?assuré|souscripteur|المؤمن له|اسم\s*المؤمن"
    ],
    generic=[r"(?:full\s*)?name|nom"],
)
INCIDENT_ON = labels(
    specific=[
        r"(?:date\s*(?:and\s*time\s*)?of\s*(?:the\s*)?|)(?:loss|incident|accident|event)(?:\s*date)?|date\s*(?:du|de\s*l')\s*(?:sinistre|incident|accident)|تاريخ\s*(?:الحادث|الحادثة)"
    ],
)
DESCRIPTION = labels(
    specific=[
        r"(?:brief\s*)?description\s*of\s*(?:the\s*)?(?:incident|loss|accident|damage|event|claim)|(?:incident|loss|accident)\s*(?:description|details)|what\s*happened|"
        r"(?:description|circonstances)\s*(?:du|de\s*l')\s*(?:sinistre|incident|accident)|وصف\s*الحادث"
    ],
    generic=[r"description|details"],
)
AMOUNT = labels(
    specific=[
        r"(?:total\s*)?amount\s*(?:claimed|of\s*(?:claim|loss))|claim(?:ed)?\s*amount|total\s*claim(?:ed)?|estimated\s*(?:loss|cost|damage)|montant\s*(?:réclamé|estimé|du\s*sinistre)|المبلغ\s*المطالب\s*به"
    ],
)
SUPPORT = labels(
    specific=[
        r"supporting\s*(?:documents?|information|evidence)|(?:attached\s*|enclosed\s*)?documents\s*(?:attached|enclosed|provided)|attachments|pièces\s*(?:jointes|justificatives)|المستندات\s*المرفقة"
    ],
)


def _paragraph(ctx: Context, wanted, limit: int) -> Candidate | None:
    """A multi-line answer written beside or below its label."""
    options: list[Candidate] = []
    for hit in find_label_hits(ctx.content, wanted):
        remainder = hit.segment.text[hit.end :].strip()
        words = []
        method = "labelled_block"
        if remainder:
            words = hit.segment.span.words_between(hit.end, len(hit.segment.text))
            method = "label_inline"
        block = collect_block(ctx, hit.line.page, hit.line.index, hit.segment, limit=limit)
        words += [w for segment in block for w in segment.words]
        if len(words) < 2:
            continue
        lines = ([remainder] if remainder else []) + [segment.text for segment in block]
        text = " ".join(lines)
        confidence = Confidence.from_method(method)
        if hit.strength == "specific":
            confidence.add("specific_label", "The label names this field exactly", 0.06)
        elif hit.strength == "generic":
            confidence.add("generic_label", "The label is generic and could mean something else", -0.10)
        options.append(Candidate(text, confidence, method, words, f"{hit.segment.text}\n{text}", hit.words).finish())
    return best(options)


def extract(ctx: Context) -> dict[str, Candidate | None]:
    dates = date_parser(ctx)
    claimed = best(find_labelled(ctx, AMOUNT, amount_parser(ctx)))
    return {
        "claim_reference": best(find_labelled(ctx, REFERENCE, identifier_parser(minimum=3))),
        "policy_reference": best(find_labelled(ctx, POLICY, identifier_parser(allow_spaces=True, minimum=4))),
        "claim_date": best(find_labelled(ctx, CLAIMED_ON, dates)),
        "insured_party": find_party(ctx, INSURED)[0],
        "incident_date": best(find_labelled(ctx, INCIDENT_ON, dates)),
        "incident_description": _paragraph(ctx, DESCRIPTION, 12),
        "claimed_amount": claimed,
        "currency": find_currency_candidate(ctx, claimed, CURRENCY),
        "supporting_information": _paragraph(ctx, SUPPORT, 6),
    }
