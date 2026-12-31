"""One test for each mistake the benchmark revealed, rebuilt with invented documents.

See docs/BENCHMARK_REPORT.md. The benchmark's own documents are not part of the repository.
"""

import pytest

from app.services.classification.rules import classify
from app.services.extraction.engine import extract_fields
from app.services.extraction.finders import Context
from app.services.extraction.parsers import find_amounts, find_currency, find_dates
from app.services.extraction.party_names import find_parties
from app.services.layout import DocumentContent, Page, Word, build_lines
from app.services.validation.rules import validate
from tests.factories import pdf
from tests.helpers import analyse, values


def slip(*rows: str | tuple[str, str], width: int = 600) -> DocumentContent:
    """A scanned till slip. A pair is a label on the left and its value at the right edge."""
    words = []
    for index, row in enumerate(rows):
        top = 20 + index * 30
        left, right = (row, "") if isinstance(row, str) else row
        x = 20.0
        for text in left.split():
            words.append(Word(text, x, top, x + 9 * len(text), top + 16, 1, 0.95))
            x += 9 * len(text) + 7
        x = width - 20 - 9 * len(right)
        for text in right.split():
            words.append(Word(text, x, top, x + 9 * len(text), top + 16, 1, 0.95))
            x += 9 * len(text) + 7
    lines = build_lines(words, 1, ocr=True)
    return DocumentContent([Page(1, width, 40 + 30 * len(rows), lines, method="ocr", ocr_confidence=0.95)])


def read(content: DocumentContent, language: str | None = "en") -> tuple[str, dict]:
    kind = classify(content)
    fields = extract_fields(kind.type, Context(content, language))
    return kind.type, {item.name: item for item in fields}


# ------------------------------------------------------------------ receipts


def test_receipt_is_recognised_by_total_cash_and_change() -> None:
    kind, fields = read(
        slip(("1 Plum tart", "13.00"), ("2 Tea", "8.40"), ("TOTAL", "21.40"), ("CASH", "50.00"), ("CHANGE", "28.60"))
    )
    assert kind == "receipt"
    assert fields["total_amount"].value == 21.4


def test_short_price_list_with_a_total_is_a_receipt_but_stays_uncertain() -> None:
    kind = classify(slip(("Plum tart", "13.00"), ("Green tea", "8.40"), ("Total", "21.40")))
    assert kind.type == "receipt" and kind.uncertain


@pytest.mark.parametrize("mark", [".", ","])
def test_prices_in_thousands(mark: str) -> None:
    rows = [("1 Nasi", f"16{mark}500"), ("1 Teh", f"13{mark}000"), ("TOTAL", f"29{mark}500"), ("CASH", f"50{mark}000")]
    _, fields = read(slip(*rows), "fr")
    assert fields["total_amount"].value == 29500


def test_reading_dots_as_thousands_is_stated_and_costs_confidence() -> None:
    _, fields = read(slip(("1 Nasi", "16.500"), ("1 Teh", "13.000"), ("TOTAL", "29.500"), ("CHANGE", "500")))
    assert "dots_group" in {item["code"] for item in fields["total_amount"].factors}


def test_a_single_dotted_price_is_less_certain_than_many() -> None:
    few = read(slip("Receipt no: 5512", ("TOTAL", "29.500"), "Cashier: Amina"))[1]["total_amount"]
    many = read(slip(("1 Nasi", "16.500"), ("1 Teh", "13.000"), ("TOTAL", "29.500"), ("CHANGE", "500")))[1][
        "total_amount"
    ]
    assert few.value == many.value == 29500 and few.confidence < many.confidence


def test_three_decimals_are_kept_where_the_currency_has_them() -> None:
    _, fields = read(slip(("Dates", "1.250"), ("Coffee", "2.500"), ("TOTAL KWD", "3.750"), ("CASH", "5.000")))
    assert fields["total_amount"].value == 3.75


@pytest.mark.parametrize(
    "label", ["Total Tendered", "Total without VAT", "Total savings", "Total items", "Total in words"]
)
def test_other_totals_are_not_the_amount_to_pay(label: str) -> None:
    rows = [("Tea", "8.40"), ("Total", "21.40"), (label, "99.00"), ("Cash", "99.00"), ("Change", "77.60")]
    assert read(slip(*rows))[1]["total_amount"].value == 21.4


def test_shop_is_named_by_its_thank_you_line() -> None:
    content = slip(
        "Order number: #77-1802", "Thank you for ordering from Quince.", ("Bread", "6.00"), ("Total", "6.00")
    )
    kind, fields = read(content)
    assert (kind, fields["merchant"].value) == ("receipt", "Quince")


def test_amount_inside_a_sentence_below_a_label_is_not_its_value() -> None:
    content = slip(
        ("Tea", "12.00"),
        "Total:",
        "VAT value of 9.65 is already included in the amount",
        ("Cash", "20.00"),
        ("Change", "8.00"),
    )
    assert read(content)[1]["total_amount"].value is None


# ------------------------------------------------------------------ invoices


def invoice(*rows: tuple[str, str], top: list[str] | None = None) -> bytes:
    placed = [
        (60, 60 + 14 * i, text) for i, text in enumerate(top or ["Sorrel Works Ltd", "9 Quay Road", "Leith EH6 6AA"])
    ]
    placed += [(60, 140, "INVOICE", 18), (60, 170, "Invoice number: SW-311"), (60, 186, "Invoice date: 14 May 2026")]
    for index, (label, amount) in enumerate(rows):
        placed += [(300, 300 + 18 * index, label), (480, 300 + 18 * index, amount)]
    return pdf(placed)


def test_discount_and_shipping_are_part_of_the_sum() -> None:
    _, fields, _ = analyse(
        invoice(
            ("Subtotal", "200.00"), ("Discount", "-20.00"), ("Shipping", "15.00"), ("VAT", "36.00"), ("Total", "231.00")
        )
    )
    found = values(fields)
    assert (found["discount"], found["other_charges"], found["total_amount"]) == (-20, 15, 231)
    assert "arithmetic_agrees" in {item["code"] for item in fields["total_amount"].factors}


def test_underscores_in_labels() -> None:
    _, fields, _ = analyse(invoice(("SUB_TOTAL", "100.00"), ("TAX", "20.00"), ("TOTAL", "120.00")))
    assert fields["subtotal"].value == 100


@pytest.mark.parametrize("label", ["SUB_TOTAL:", "SUB TOTAL:", "Sub total:", "SUBTOTAL:", "SOUS TOTAL :"])
def test_a_subtotal_is_never_the_total(label: str) -> None:
    """The amounts do not add up here, so nothing but the label tells the two apart."""
    _, fields, _ = analyse(invoice((label, "100.00"), ("TAX:", "20.00"), ("TOTAL:", "125.00")))
    found = values(fields)
    assert (found["subtotal"], found["total_amount"]) == (100, 125)
    # The reviewer must be told about the wrong sum. Reading the subtotal as the total kept this quiet.
    assert "total_mismatch" in {issue.code for issue in validate("invoice", found)}


@pytest.mark.parametrize("label", ["SUB_TOTAL:", "SUB TOTAL:", "Sub total:"])
def test_a_subtotal_alone_leaves_the_total_empty(label: str) -> None:
    _, fields, _ = analyse(invoice((label, "100.00"), ("TAX:", "20.00")))
    assert fields["subtotal"].value == 100
    assert fields["total_amount"].value is None


@pytest.mark.parametrize("due", ["DUE DATE:", "Due date:"])
@pytest.mark.parametrize("issued", ["DATE: 5 January 2026", None])
def test_a_due_date_is_never_the_invoice_date(due: str, issued: str | None) -> None:
    rows = ["INVOICE NUMBER: SW-311", *([issued] if issued else []), f"{due} 4 February 2026", "TOTAL: 125.00 EUR"]
    placed = [(60, 60, "Sorrel Works Ltd"), (60, 110, "INVOICE", 18)]
    _, fields, _ = analyse(pdf(placed + [(60, 150 + 18 * i, row) for i, row in enumerate(rows)]))
    assert fields["due_date"].value == "2026-02-04"
    assert fields["invoice_date"].value == ("2026-01-05" if issued else None)


def dated(title: str, *rows: str) -> dict:
    """The values of a small document with one label and value on each line."""
    placed = [(60, 60, "Sorrel Works Ltd"), (60, 110, title, 18)]
    return values(analyse(pdf(placed + [(60, 150 + 18 * i, row) for i, row in enumerate(rows)]))[1])


@pytest.mark.parametrize(
    "other",
    [
        "Date d'échéance : 04/02/2026",
        "DATE D'ÉCHÉANCE : 04/02/2026",
        "Date limite de paiement : 04/02/2026",
        "Date de livraison : 04/02/2026",
        "Date due: 04/02/2026",
        "Date of delivery: 04/02/2026",
    ],
)
def test_a_longer_date_label_is_not_the_invoice_date(other: str) -> None:
    rows = ("Invoice number: SW-311", other, "Total: 125.00 EUR")
    assert dated("INVOICE", "Date: 05/01/2026", *rows)["invoice_date"] == "2026-01-05"
    assert dated("INVOICE", *rows)["invoice_date"] is None


@pytest.mark.parametrize(
    "own", ["Date de facture : 04/02/2026", "Date d'émission : 04/02/2026", "Date of invoice: 04/02/2026"]
)
def test_longer_labels_that_do_mean_the_invoice_date(own: str) -> None:
    assert dated("INVOICE", "Invoice number: SW-311", own, "Total: 125.00 EUR")["invoice_date"] == "2026-02-04"


@pytest.mark.parametrize("other", ["Date de livraison : 04/02/2026", "Date required: 04/02/2026"])
def test_a_delivery_date_is_not_the_date_of_the_order(other: str) -> None:
    found = dated("PURCHASE ORDER", "PO number: PO-311", "Date: 05/01/2026", other, "Total: 125.00 EUR")
    assert found["issue_date"] == "2026-01-05"


@pytest.mark.parametrize("other", ["Date of loss: 02/01/2026", "Date of birth: 02/01/1980"])
def test_another_date_is_not_the_date_of_the_claim(other: str) -> None:
    rows = ("Claim number: C-3111", "Policy number: P-77120", "Date: 05/01/2026", other, "Amount claimed: 90.00 GBP")
    assert dated("INSURANCE CLAIM FORM", *rows)["claim_date"] == "2026-01-05"


def test_printed_tax_total_wins_over_one_rate() -> None:
    _, fields, _ = analyse(
        invoice(
            ("Total HT", "300,00 €"),
            ("TVA 20%", "40,00 €"),
            ("TVA 5,5%", "5,50 €"),
            ("Total taxes", "45,50 €"),
            ("Total TTC", "345,50 €"),
        )
    )
    assert fields["tax_amount"].value == 45.5


def test_a_payment_instruction_does_not_name_the_customer() -> None:
    data = invoice(
        ("Total TTC", "120,00 €"), top=["Atelier Sureau SARL", "Facture à régler par virement sur le compte suivant :"]
    )
    assert "virement" not in str(analyse(data)[1]["customer_name"].value)


def test_tax_number_stops_before_the_next_number() -> None:
    data = invoice(("Total", "120,00 €"), top=["Atelier Sureau SARL", "TVA : FR11999999998 - SIRET : 99999999800010"])
    assert analyse(data)[1]["tax_id"].value == "FR11999999998"


def test_customer_tax_number_is_not_the_issuers() -> None:
    data = invoice(("Total", "120,00 €"), top=["Atelier Sureau SARL", "N° TVA client : FR19787878784"])
    assert analyse(data)[1]["tax_id"].value is None


def test_letterhead_followed_by_a_labelled_address() -> None:
    placed = [
        (60, 60, "INVOICE", 18),
        (60, 90, "Hazel-Birch"),
        (60, 104, "Address: 12 Mill Lane"),
        (60, 118, "Ayr, KA7 1AA"),
    ]
    _, fields, _ = analyse(pdf([*placed, (60, 170, "Invoice number: 9921"), (300, 300, "Total"), (480, 300, "12.00")]))
    assert fields["vendor_name"].value == "Hazel-Birch"


# ----------------------------------------------------------- numbers and dates


@pytest.mark.parametrize(
    ("text", "code"), [("Rp 45.500", "IDR"), ("Total LE 88.00", "EGP"), ("١٢ جنيه", "EGP"), ("L.E 12.00", "EGP")]
)
def test_currencies_on_receipts(text: str, code: str) -> None:
    assert find_currency(text)[0] == code


def test_thousands_separated_by_a_mark_and_a_space() -> None:
    assert [int(item.value) for item in find_amounts("40. 000", whole=True)] == [40000]


@pytest.mark.parametrize("text", ["26 th March 2026", "26.03.2026"])
def test_date_styles(text: str) -> None:
    assert find_dates(text, day_first=False)[0].value.isoformat() == "2026-03-26"


# ----------------------------------------------------------------- contracts


@pytest.mark.parametrize(
    ("text", "names"),
    [
        (
            'This Agreement is made between Sorrel Works, Inc., a Delaware corporation ("Supplier"), and Quince Ltd. (the "Buyer").',
            ["Sorrel Works, Inc.", "Quince Ltd."],
        ),
        (
            "PARTIES (1) Sorrel Works Limited, whose registered office is at 9 Quay Road; and (2) Quince Limited, a company of Leith.",
            ["Sorrel Works Limited", "Quince Limited"],
        ),
        ("Party A (Shipper): Sorrel Co., Ltd. Party B (Carrier): Quince Ltd.", ["Sorrel Co., Ltd.", "Quince Ltd."]),
    ],
)
def test_party_lists(text: str, names: list[str]) -> None:
    assert [party.name.rstrip(".") for party in find_parties(text)] == [name.rstrip(".") for name in names]


def contract(*sentences: str) -> bytes:
    lines = [(60, 120 + 22 * i, sentence) for i, sentence in enumerate(sentences)]
    return pdf([(60, 60, "SUPPLY AGREEMENT", 18), *lines])


def test_term_defined_as_effective_date() -> None:
    data = contract(
        "This Agreement is made on 3 March 2026 by the parties named below.",
        "It takes effect on 1 April 2026 (the “Effective Date”).",
        "Governing law: the law of Scotland. Either party may end it on notice.",
    )
    assert analyse(data)[1]["effective_date"].value == "2026-04-01"


def test_automatic_extension_counts_as_renewal() -> None:
    data = contract(
        "This Agreement is made between the parties. Governing law: the law of Scotland.",
        "The term shall be automatically extended for successive periods of one year.",
    )
    assert "automatically extended" in analyse(data)[1]["renewal_terms"].value


def test_a_heading_in_the_plural_is_still_a_purchase_order() -> None:
    """A public set of ten orders was filed as "other", with every field empty, because of one letter."""
    data = pdf(
        [
            (60, 60, "Purchase Orders", 20),
            *[(x, 110, text) for x, text in ((60, "Order ID"), (200, "Order Date"), (340, "Customer Name"))],
            *[(x, 130, text) for x, text in ((60, "77120"), (200, "2026-03-14"), (340, "Ines Calloway"))],
        ]
    )
    kind, found, _ = analyse(data)
    assert kind.type == "purchase_order"
    assert (found["po_number"].value, found["issue_date"].value, found["buyer"].value) == (
        "77120",
        "2026-03-14",
        "Ines Calloway",
    )
