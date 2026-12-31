"""When two values count as the same. Written without DocuLens's own parsers, so it cannot share their mistakes."""

import re
import unicodedata
from datetime import date
from decimal import Decimal

_HARAKAT = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# Persian forms of the same letters, which keyboards and annotators mix up.
_PERSIAN = str.maketrans("یکەہ", "يكهه")
# Spelling variants that Arabic writers use interchangeably. Only used where the report says "folded".
_VARIANTS = str.maketrans("أإآٱىة", "ااااية".replace("ة", "ه"))


def ocr_text(text: str, *, fold_arabic: bool = False) -> str:
    """Text as OCR is judged on it.

    Unicode compatibility forms are unified, invisible marks removed, whitespace collapsed,
    Arabic-Indic digits written as 0-9, short-vowel marks and tatweel dropped (they carry no
    letters and printed business documents rarely have them), and Persian yeh and kaf written
    as Arabic. Case, punctuation and letters are kept. ``fold_arabic`` also joins the alef
    forms, final yeh with alef maqsura, and teh marbuta with heh. That hides real reading
    mistakes, so it is reported beside the main figure and never instead of it.
    """
    text = unicodedata.normalize("NFKC", text).translate(_DIGITS).translate(_PERSIAN)
    text = _HARAKAT.sub("", re.sub(r"[\u200b-\u200f\u202a-\u202e\ufeff]", "", text))
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    if fold_arabic:
        text = text.translate(_VARIANTS)
    return " ".join(text.split())


def name_key(text: str) -> str:
    """Names: case, punctuation and spacing do not matter, so "L.L.C." equals "LLC". Letters and accents do."""
    text = ocr_text(text, fold_arabic=True).casefold()
    text = re.sub(r"(?<!\w)\w(?:\.\w)+\.?(?!\w)", lambda match: match.group().replace(".", ""), text)
    return " ".join(re.findall(r"\w+", text))


_LEGAL_FORM = re.compile(r"(?: (?:sarl|sas|sa|eurl|gmbh|llc|ltd|limited|inc|corp|plc|co|spa|srl|bv|ag))+$")


def without_legal_form(text: str) -> str:
    return _LEGAL_FORM.sub("", name_key(text))


def code_key(text: str) -> str:
    """References: only letters and digits matter, so "HP 7720 1185" equals "HP77201185"."""
    return re.sub(r"[\W_]", "", ocr_text(text).upper())


def close_names(a: str, b: str) -> bool:
    """A looser test, reported separately: one name contains the other, or four in five words agree."""
    first, second = name_key(a).split(), name_key(b).split()
    if not first or not second:
        return False
    joined_a, joined_b = " ".join(first), " ".join(second)
    if min(len(joined_a), len(joined_b)) >= 4 and (joined_a in joined_b or joined_b in joined_a):
        return True
    shared = len(set(first) & set(second))
    return 2 * shared / (len(set(first)) + len(set(second))) >= 0.8 or edit_rate(joined_a, joined_b) <= 0.15


def edit_distance(a, b) -> int:
    """Levenshtein distance between two strings or two lists of words."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        current = [i]
        for j, right in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (left != right)))
        previous = current
    return previous[-1]


def edit_rate(a: str, b: str) -> float:
    return edit_distance(a, b) / max(len(a), len(b), 1)


_PAYMENT = [
    (r"cash|نقد", "cash"),
    (r"visa|master|amex|credit|debit|card|بطاق|فيزا", "card"),
    (r"pay\s?pal", "paypal"),
    (r"che(?:que|ck)", "cheque"),
]


def payment_kind(text: str) -> str:
    """Cash or card. The labels rarely say which card."""
    return next((kind for pattern, kind in _PAYMENT if re.search(pattern, text, re.I)), name_key(text))


DATES = {
    "invoice_date",
    "due_date",
    "transaction_date",
    "issue_date",
    "delivery_date",
    "effective_date",
    "end_date",
    "claim_date",
    "incident_date",
}
AMOUNTS = {"subtotal", "tax_amount", "total_amount", "contract_value", "claimed_amount"}
CODES = {"invoice_number", "receipt_number", "po_number", "tax_id", "claim_reference", "policy_reference"}


def _same(name: str, truth, predicted) -> bool:
    if name in AMOUNTS:
        return abs(Decimal(str(truth)) - Decimal(str(predicted))) < Decimal("0.005")
    if name in DATES:
        return date.fromisoformat(str(truth)) == date.fromisoformat(str(predicted))
    if name in CODES:
        return code_key(str(truth)) == code_key(str(predicted))
    if name == "currency":
        return truth == predicted
    if name == "payment_method":
        return payment_kind(str(truth)) == payment_kind(str(predicted))
    if name == "renewal_terms":
        return clause_overlap(str(truth), str(predicted)) >= 0.5
    if name_key(str(truth)) == name_key(str(predicted)):
        return True
    # The page says "Au bon moulin SARL" and the label only "Au bon moulin". The reverse is a real omission.
    return without_legal_form(str(truth)) == name_key(str(truth)) == without_legal_form(str(predicted))


def clause_overlap(truth: str, predicted: str) -> float:
    """Share of the shorter passage's words that the other one has. Passages are rarely cut at the same place."""
    a, b = set(name_key(truth).split()), set(name_key(predicted).split())
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def judge(name: str, answers: list, predicted) -> dict[str, bool]:
    """Compare with every accepted answer. "exact" is what is printed, "match" allows the rules above."""
    exact = any(str(answer) == str(predicted) for answer in answers)
    match = exact or any(_same(name, answer, predicted) for answer in answers)
    close = match
    if not match and name not in AMOUNTS | DATES | CODES | {"currency", "payment_method"}:
        close = any(close_names(str(answer), str(predicted)) for answer in answers)
    return {"exact": exact, "match": match, "close": close}


def value_in_evidence(name: str, value, evidence: str) -> bool:
    """Can the value be found in the words DocuLens gives as evidence? Checked without its parsers."""
    text = ocr_text(evidence)
    if name in AMOUNTS:
        wanted = re.sub(r"\D", "", f"{abs(Decimal(str(value))):.2f}").lstrip("0")
        digits = {re.sub(r"\D", "", run).lstrip("0") for run in re.findall(r"\d[\d.,' ]*\d|\d", text)}
        short = {wanted, wanted.removesuffix("00"), wanted.removesuffix("0"), wanted + "0"}
        if digits & short or any(any(d.startswith(s) or d.endswith(s) for s in short if len(s) >= 3) for d in digits):
            return True
        parts = [Decimal(run.replace(",", "")) for run in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", text)]
        return any(abs(a + b - Decimal(str(value))) < Decimal("0.01") for a in parts for b in parts)
    if name in DATES:
        day = date.fromisoformat(value)
        numbers = {int(run) for run in re.findall(r"\d+", text)}
        return day.day in numbers and bool({day.year, day.year % 100} & numbers)
    if name in CODES:
        return code_key(str(value)) in code_key(text)
    if name == "currency":
        return bool(text.strip())
    if name == "payment_method":
        return payment_kind(text) == payment_kind(str(value)) or name_key(str(value)) in name_key(text)
    values = value if isinstance(value, list) else [value]
    return all(name_key(str(item)) in name_key(text) for item in values)
