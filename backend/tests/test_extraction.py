"""Structured extraction for every document type, on native PDFs."""

import pytest

from app.services.extraction.engine import overall_confidence
from app.services.extraction.schema import schema_for
from tests import factories
from tests.conftest import SAMPLES
from tests.helpers import analyse, values


def test_invoice_sample() -> None:
    _, fields, _ = analyse(SAMPLES / "invoice-halden-pryce.pdf")
    found = values(fields)
    items = found.pop("line_items")
    assert found == {
        "invoice_number": "HP-20418",
        "invoice_date": "2026-03-04",
        "due_date": "2026-04-03",
        "payment_terms": "Net 30",
        "payment_status": None,
        "vendor_name": "Halden & Pryce Stationers LLC",
        "vendor_address": "418 Larkspur Avenue, Suite 12\nPortland, OR 97205",
        "tax_id": "84-5550173",
        "customer_name": "Lumen Ridge Consulting",
        "customer_address": "2200 Harbor Steps, Floor 7\nSeattle, WA 98101",
        "currency": "USD",
        "subtotal": 1451.6,
        "discount": None,
        "other_charges": None,
        "tax_amount": 119.76,
        "total_amount": 1571.36,
    }
    assert len(items) == 4
    assert items[0] == {
        "description": "Recycled copier paper, A4, 80 gsm (box of 5)",
        "quantity": 24,
        "unit_price": 31.5,
        "amount": 756,
    }


def test_french_invoice_sample() -> None:
    found = values(analyse(SAMPLES / "facture-atelier-corbeau.pdf")[1])
    assert found["invoice_number"] == "2026-0117"
    assert found["vendor_name"] == "Atelier Corbeau SARL", "a name wrapped over two lines is joined"
    assert found["customer_name"] == "Maison Verdier & Fils"
    assert found["tax_id"] == "FR32 555 019 874"
    assert (found["subtotal"], found["tax_amount"], found["total_amount"], found["currency"]) == (
        1327,
        265.4,
        1592.4,
        "EUR",
    )
    assert [item["amount"] for item in found["line_items"]] == [720, 222, 385]


def test_missing_fields_stay_empty() -> None:
    fields = analyse(SAMPLES / "invoice-tessellate-7731.pdf")[1]
    for name in ("due_date", "tax_id", "payment_terms", "payment_status", "customer_address"):
        item = fields[name]
        assert (item.value, item.confidence, item.evidence, item.method) == (None, None, None, None), name


def test_invoice_with_two_taxes_adds_them() -> None:
    fields = analyse(factories.canadian_invoice())[1]
    found = values(fields)
    assert (found["subtotal"], found["tax_amount"], found["total_amount"]) == (741, 88.92, 829.92)
    assert found["currency"] == "CAD", "a Canadian address settles what $ means"
    assert found["due_date"] == "2026-02-28"
    assert found["vendor_name"] == "Pinegrove Landscaping Inc."
    assert found["customer_name"] == "Cedar Hollow Condominiums"
    assert "GST" in fields["tax_amount"].evidence and "PST" in fields["tax_amount"].evidence


def test_table_continues_on_the_next_page() -> None:
    fields = analyse(factories.two_page_invoice())[1]
    items = fields["line_items"].value
    assert len(items) == 34
    assert sum(item["amount"] for item in items) == 1000
    assert {box["page"] for box in fields["line_items"].boxes} == {1, 2}
    assert fields["total_amount"].page == 2


def test_purchase_order_sample() -> None:
    found = values(analyse(SAMPLES / "purchase-order-88213.pdf")[1])
    items = found.pop("line_items")
    assert found == {
        "po_number": "PO-88213",
        "issue_date": "2026-01-19",
        "delivery_date": "2026-02-27",
        "buyer": "Brightwater Fabrication Inc.",
        "buyer_address": "77 Foundry Road\nHamilton, ON L8L 4X2",
        "supplier": "Norrvik Steel & Tool",
        "supplier_address": "1250 Quai de la Marine\nMontréal, QC H3C 2N6",
        "currency": "CAD",
        "total_amount": 11701.2,
    }
    assert [item["code"] for item in items] == ["NS-1040", "NS-2210", "NS-3307", "NS-4102", "NS-5518"]
    assert items[2]["quantity"] == 120


def test_french_purchase_order() -> None:
    found = values(analyse(factories.french_order())[1])
    assert (found["po_number"], found["issue_date"], found["delivery_date"]) == (
        "BC-2026-044",
        "2026-03-03",
        "2026-03-24",
    )
    assert (found["buyer"], found["supplier"]) == ("Clinique des Glycines", "Papeterie Lormont SAS")
    assert found["total_amount"] == 268.5


def test_receipt() -> None:
    found = values(analyse(factories.cash_receipt())[1])
    assert found["merchant"] == "Bayside Hardware"
    assert found["transaction_date"] == "2026-03-27"
    assert found["payment_method"] == "Cash"
    assert (found["subtotal"], found["tax_amount"], found["total_amount"], found["currency"]) == (
        40.45,
        3.03,
        43.48,
        "USD",
    )
    assert [(i["description"], i["quantity"], i["amount"]) for i in found["line_items"]] == [
        ("Claw hammer", None, 18.99),
        ("Wood screws", 3, 11.97),
        ("Paint brush set", None, 9.49),
    ]


def test_contract_sample() -> None:
    fields = analyse(SAMPLES / "consulting-services-agreement.pdf")[1]
    found = values(fields)
    assert found["contract_title"] == "Consulting Services Agreement"
    assert found["parties"] == ["Lumen Ridge Consulting LLC", "Oakmere Regional Library Trust"]
    assert (found["effective_date"], found["end_date"]) == ("2026-02-01", "2027-01-31")
    assert (found["contract_value"], found["currency"]) == (48500, "USD")
    assert found["renewal_terms"].startswith("This Agreement will renew automatically")
    assert found["renewal_terms"].endswith("current period.")
    assert {"Termination", "Confidentiality", "Governing law", "Liability"} <= {
        clause["category"] for clause in found["clauses"]
    }
    assert "2026-02-15" in {note["date"] for note in found["important_dates"]}


def test_french_contract() -> None:
    found = values(analyse(factories.french_contract())[1])
    assert found["parties"] == ["Atelier Bruyère", "Domaine de Kervalan"]
    assert (found["effective_date"], found["end_date"], found["contract_value"]) == ("2026-04-01", "2027-03-31", 24600)
    assert "tacite reconduction" in found["renewal_terms"]


def test_contract_without_a_total_has_no_value() -> None:
    page = factories.pdf(
        [
            (50, 60, "Mutual Non-Disclosure Agreement", 17),
            (50, 100, "This Agreement is entered into on 5 May 2026 between Alder Works Ltd (the First Party),"),
            (50, 115, "and Birch Labs Ltd (the Second Party). A deposit of $250.00 may be requested for samples."),
        ]
    )
    kind, fields, _ = analyse(page)
    assert kind.type == "contract"
    assert fields["contract_value"].value is None
    assert fields["effective_date"].value is None, "a signing date is not presented as an effective date"


def test_insurance_claim() -> None:
    found = values(analyse(factories.french_claim())[1])
    assert (found["claim_reference"], found["policy_reference"]) == ("SIN-77410", "4400 9921")
    assert (found["incident_date"], found["claim_date"]) == ("2026-01-11", "2026-01-13")
    assert found["insured_party"] == "Solène Kermarrec"
    assert found["incident_description"].startswith("Une branche") and found["incident_description"].endswith(
        "endommagés."
    )
    assert (found["claimed_amount"], found["currency"]) == (1940, "EUR")


# ------------------------------------------------------ evidence and confidence


@pytest.mark.parametrize(
    "filename", ["invoice-halden-pryce.pdf", "purchase-order-88213.pdf", "consulting-services-agreement.pdf"]
)
def test_every_value_carries_evidence(filename: str) -> None:
    kind, fields, content = analyse(SAMPLES / filename)
    assert set(fields) == {spec.name for spec in schema_for(kind.type).fields}
    for item in fields.values():
        if item.value is None:
            continue
        assert item.evidence and item.method and item.page
        assert 0.05 <= item.confidence <= 0.98
        assert item.boxes and any(box["role"] == "value" for box in item.boxes)
        for box in item.boxes:
            assert 0 <= box["x"] <= 1 and 0 <= box["y"] <= 1 and box["w"] > 0 and box["h"] > 0
            assert 1 <= box["page"] <= len(content.pages)


def test_evidence_box_covers_the_value() -> None:
    _, fields, content = analyse(SAMPLES / "invoice-halden-pryce.pdf")
    box = next(b for b in fields["total_amount"].boxes if b["role"] == "value")
    page = content.page(1)
    inside = [
        w.text
        for line in page.lines
        for w in line.words
        if box["x"] - 0.001 <= w.x0 / page.width
        and w.x1 / page.width <= box["x"] + box["w"] + 0.001
        and box["y"] - 0.001 <= w.y0 / page.height <= box["y"] + box["h"]
    ]
    assert inside == ["$1,571.36"]


def test_score_is_the_sum_of_its_stated_reasons() -> None:
    for item in analyse(SAMPLES / "invoice-tessellate-7731.pdf")[1].values():
        if item.value is not None:
            total = sum(factor["effect"] for factor in item.factors)
            assert item.confidence == pytest.approx(min(0.98, max(0.05, total)), abs=0.005)


def test_arithmetic_moves_confidence_both_ways() -> None:
    good = analyse(SAMPLES / "invoice-halden-pryce.pdf")[1]["total_amount"]
    bad = analyse(SAMPLES / "invoice-tessellate-7731.pdf")[1]["total_amount"]
    assert "arithmetic_agrees" in {f["code"] for f in good.factors}
    assert "arithmetic_conflict" in {f["code"] for f in bad.factors}
    assert good.confidence - bad.confidence > 0.2


def test_ambiguous_date_lowers_confidence_unless_the_document_settles_it() -> None:
    clear = analyse(factories.us_letter_invoice("27/03/2026"))[1]["invoice_date"]
    unclear = analyse(factories.us_letter_invoice("03/04/2026"))[1]["invoice_date"]
    assert unclear.confidence < clear.confidence
    assert "ambiguous_date" in {f["code"] for f in unclear.factors}
    month_first = analyse(factories.us_letter_invoice("03/04/2026"), prefer_day_first=False)[1]["invoice_date"]
    assert (unclear.value, month_first.value) == ("2026-04-03", "2026-03-04")


def test_missing_required_fields_pull_the_overall_score_down() -> None:
    kind, fields, _ = analyse(SAMPLES / "invoice-halden-pryce.pdf")
    complete = overall_confidence(kind.type, list(fields.values()))
    fields["invoice_number"].value = None
    assert overall_confidence(kind.type, list(fields.values())) < complete
    for item in fields.values():
        item.value = None
    assert overall_confidence(kind.type, list(fields.values())) == 0


def test_ordinary_sentence_is_not_offered_as_the_vendor() -> None:
    page = factories.pdf(
        [
            (50, 60, "Invoice", 18),
            (50, 100, "Invoice number: 77-B"),
            (50, 132, "Please settle promptly"),
            (50, 170, "Total due: $410.00"),
        ]
    )
    assert analyse(page)[1]["vendor_name"].value is None
