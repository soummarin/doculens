"""Where a file with several documents might be divided. It is only ever a suggestion."""

import pytest

from app.models import Document
from app.services.splitting import split_warning, suggest_splits
from tests.factories import canadian_invoice, pdf
from tests.helpers import read_pdf

BODY = [
    (50, 200 + 16 * n, "The parties agree on the terms that are written in this part of the text.") for n in range(12)
]


def pages(*content, **options):
    return read_pdf(pdf(*content, **options)).pages


def invoice(number: str, *extra):
    return [
        (50, 60, "INVOICE", 22),
        (50, 110, f"Invoice number: {number}"),
        (50, 150, "Description"),
        (450, 150, "Amount"),
        (50, 170, "Hedge trimming"),
        (450, 170, "90.00"),
        (50, 200, "Total due"),
        (450, 200, "90.00"),
        *extra,
    ]


def contract(title: str = "SUPPLY AGREEMENT"):
    return [(200, 60, title, 18), (50, 120, "This agreement is made between Alder Ltd and Birch Ltd."), *BODY]


def codes(point) -> set[str]:
    return {reason.code for reason in point.reasons}


def test_two_invoices_are_two_documents():
    (point,) = suggest_splits(pages(invoice("A-100"), invoice("A-101")))
    assert point.page == 2
    assert {"title", "new_number", "second_total"} <= codes(point)
    assert point.points == sum(reason.points for reason in point.reasons)


def test_the_same_number_keeps_pages_together():
    assert suggest_splits(pages(invoice("A-100"), invoice("A-100"))) == []


def test_an_invoice_after_a_contract():
    found = suggest_splits(pages(contract(), BODY, invoice("A-100")))
    assert [point.page for point in found] == [3]
    assert "other_type" in codes(found[0])


@pytest.mark.parametrize(
    "second",
    [
        pytest.param(BODY, id="plain text"),
        pytest.param(contract(), id="its own title again"),
        pytest.param([(200, 60, "SCHEDULE 2", 18), (200, 90, "SERVICE AGREEMENT", 18), *BODY], id="a schedule"),
        pytest.param([(50, 60, "ARTICLE VI"), (200, 90, "DURATION OF AGREEMENT", 16), *BODY], id="a later article"),
        pytest.param([(50, 60, "that was named in the lease agreement above."), *BODY], id="middle of a sentence"),
        pytest.param([*contract("LEASE AGREEMENT"), (500, 800, "Page 2 of 3")], id="it says page 2"),
    ],
)
def test_a_page_that_continues_the_contract(second):
    assert suggest_splits(pages(contract(), second)) == []


def test_page_one_starts_a_document():
    (point,) = suggest_splits(pages([*BODY, (500, 800, "Page 1 of 1")], [*BODY, (500, 800, "Page 1 of 2")]))
    assert codes(point) == {"page_one"}


def test_another_shape_alone_is_not_enough():
    upright, wide = pages(BODY)[0], pages(BODY, size=(842, 595))[0]
    wide.number = 2
    assert suggest_splits([upright, wide]) == []


def test_one_page_has_nothing_to_split():
    assert suggest_splits(pages(invoice("A-100"))) == []
    assert split_warning(pages(invoice("A-100"))) is None


def test_the_warning_stays_short():
    message = split_warning(pages(*(invoice(f"A-{n}") for n in range(100, 106))))["message"]
    assert "page 2 (" in message and "page 4 (" in message and "page 5" not in message
    assert "and 2 more" in message


def test_the_reviewer_is_told_and_nothing_is_split(processed, session):
    workspace = processed(pdf(invoice("A-100"), invoice("A-101")), name="two.pdf")
    (warning,) = workspace["warnings"]
    assert warning["code"] == "several_documents"
    assert "page 2" in warning["message"] and "Nothing was divided" in warning["message"]
    assert session.query(Document).count() == 1


def test_an_ordinary_invoice_has_no_warning(processed):
    assert processed(canadian_invoice())["warnings"] == []
