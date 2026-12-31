"""Documents that match no known type: a title, a reference and the dates mentioned."""

import re

from app.services.extraction import confidence as c
from app.services.extraction.contract import dates_mentioned
from app.services.extraction.finders import (
    Candidate,
    Context,
    best,
    date_parser,
    find_labelled,
    identifier_parser,
    labels,
)

REFERENCE = labels(
    specific=[r"(?:reference|ref\.?|document|file|case)\s*(?:number|no\.?|n°|#)|référence|المرجع"],
    generic=[r"ref\.?|réf\.?|no\.?|n°"],
)
DATE = labels(specific=[r"date|التاريخ"], generic=[r"le"])


def _title(ctx: Context) -> Candidate | None:
    page = ctx.content.pages[0]
    options = [ln for ln in page.lines[:10] if 3 <= len(ln.text.strip()) <= 110 and re.search(r"[^\W\d_]{3}", ln.text)]
    if not options:
        return None
    line = max(options, key=lambda ln: ln.height / page.median_height - ln.box[1] / page.height)
    confidence = c.Confidence.from_method("page_position")
    if line.height >= 1.2 * page.median_height:
        confidence.add("prominent", "It is among the largest text at the top of the page", 0.14)
    return Candidate(" ".join(line.text.split()), confidence, "page_position", line.words, line.text).finish()


def extract(ctx: Context) -> dict[str, Candidate | None]:
    return {
        "title": _title(ctx),
        "reference": best(find_labelled(ctx, REFERENCE, identifier_parser(minimum=3))),
        "document_date": best(find_labelled(ctx, DATE, date_parser(ctx))),
        "important_dates": dates_mentioned(ctx),
    }
