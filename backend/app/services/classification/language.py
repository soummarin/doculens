"""Document language, from script and common words. No model and no downloads."""

import re

_WORDS = {
    "en": "the and of to in for is this by with on date from invoice total amount due number payment order that will be are as at or any agreement",
    "fr": "le la les de des du et en pour est ce par avec sur au aux une un facture montant numéro paiement commande dans que qui sera sont ou date total",
}
_SETS = {code: frozenset(words.split()) for code, words in _WORDS.items()}
_ARABIC = re.compile(r"[\u0600-\u06ff]")
_LETTER = re.compile(r"[^\W\d_]")


def detect_language(text: str) -> str | None:
    """Return ``en``, ``fr`` or ``ar``, or ``None`` when the text does not show it clearly."""
    letters = len(_LETTER.findall(text))
    if letters < 15:
        return None
    if len(_ARABIC.findall(text)) / letters > 0.35:
        return "ar"
    tokens = re.findall(r"[^\W\d_]+", text.lower())
    scores = {code: sum(token in words for token in tokens) for code, words in _SETS.items()}
    accents = len(re.findall(r"[éèêàçùîôœ]", text.lower()))
    scores["fr"] += min(accents, 6)
    ranked = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
    if ranked[0][1] < 2 or ranked[0][1] == ranked[1][1]:
        return None
    return ranked[0][0]
