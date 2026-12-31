import pytest

from app.services.classification.language import detect_language
from tests import factories
from tests.conftest import SAMPLES
from tests.helpers import analyse


@pytest.mark.parametrize(
    ("filename", "kind", "language"),
    [
        ("invoice-halden-pryce.pdf", "invoice", "en"),
        ("facture-atelier-corbeau.pdf", "invoice", "fr"),
        ("invoice-tessellate-7731.pdf", "invoice", "en"),
        ("purchase-order-88213.pdf", "purchase_order", "en"),
        ("consulting-services-agreement.pdf", "contract", "en"),
    ],
)
def test_samples(filename: str, kind: str, language: str) -> None:
    result, _, content = analyse(SAMPLES / filename)
    assert (result.type, content.language) == (kind, language)
    assert result.method == "rules"
    assert result.signals, "the reasons are stored with the decision"


@pytest.mark.parametrize(
    ("build", "kind"),
    [
        (factories.canadian_invoice, "invoice"),
        (factories.two_page_invoice, "invoice"),
        (factories.french_order, "purchase_order"),
        (factories.cash_receipt, "receipt"),
        (factories.french_contract, "contract"),
        (factories.french_claim, "insurance_claim"),
    ],
)
def test_documents_the_rules_were_not_tuned_on(build, kind: str) -> None:
    assert analyse(build())[0].type == kind


def test_unrelated_documents_are_other_and_marked_uncertain() -> None:
    result = analyse(factories.plain_letter())[0]
    assert result.type == "other"
    assert result.uncertain
    assert result.confidence <= 0.6


def test_mixed_signals_lower_confidence() -> None:
    clear = analyse(factories.canadian_invoice())[0]
    mixed = analyse(
        factories.pdf(
            [
                (50, 60, "Notice", 16),
                (50, 100, "Your receipt no. 5 and invoice no. 9 relate to purchase order PO number 7."),
                (50, 120, "Supplier and buyer agree. Paid by Visa."),
            ]
        )
    )[0]
    assert mixed.confidence < clear.confidence - 0.2


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("The invoice is payable by the date shown on this page", "en"),
        ("La facture est payable à la date indiquée sur cette page", "fr"),
        ("رقم الفاتورة وتاريخ الاستحقاق والمبلغ الإجمالي", "ar"),
        ("4417 2026", None),
        ("Zxcv qwrt plmk bnvc", None),
    ],
)
def test_language_detection(text: str, language: str | None) -> None:
    assert detect_language(text) == language
