"""The figures are only worth something if the rules that produce them are right."""

import json

import pytest

from evaluation import score
from evaluation.engine import turn_boxes
from evaluation.normalise import clause_overlap, edit_distance, judge, ocr_text, value_in_evidence
from evaluation.paths import EXAMPLES, MANIFESTS
from evaluation.sources import SOURCES
from evaluation.sources.base import slash_date
from evaluation.sources.photos_ar import pounds
from evaluation.sources.photos_id import rupiah
from evaluation.truth import CATEGORIES, TextLine, TrueField, Truth


def document(**fields) -> Truth:
    return Truth(
        "d1", "s", "test", "real_photo", "x.jpg", "receipt", "en", {k: TrueField(**v) for k, v in fields.items()}
    )


def reading(**fields) -> dict:
    items = {
        name: {
            "value": value,
            "confidence": 0.8,
            "factors": [{"effect": 0.8}],
            "method": "m",
            "page": 1,
            "evidence": str(value),
            "boxes": [],
        }
        for name, value in fields.items()
    }
    return {"id": "d1", "document_type": "receipt", "fields": items, "true_boxes": {}}


def outcomes(truth: Truth, prediction: dict) -> dict[str, str]:
    return {row["field"]: row["outcome"] for row in score.score_fields(truth, prediction)}


def test_each_outcome() -> None:
    truth = document(
        total_amount={"value": 12.5},
        subtotal={"value": 10.0},
        tax_amount={"value": 2.5},
        due_date={"value": None},
        tax_id={"value": None},
    )
    found = outcomes(truth, reading(total_amount=12.50, subtotal=100.0, due_date="2026-01-01"))
    assert found == {
        "total_amount": "correct",
        "subtotal": "wrong",
        "tax_amount": "missed",
        "due_date": "invented",
        "tax_id": "correctly_empty",
    }


def test_fields_without_a_label_are_not_scored() -> None:
    assert outcomes(document(total_amount={"value": 1.0}), reading(total_amount=1.0, merchant="Unknown")) == {
        "total_amount": "correct"
    }


def test_the_right_number_in_the_wrong_currency_is_wrong() -> None:
    truth = document(total_amount={"value": 12.5}, currency={"value": "EGP"})
    assert outcomes(truth, reading(total_amount=12.5, currency="EUR"))["total_amount"] == "wrong"
    assert outcomes(truth, reading(total_amount=12.5, currency="EGP"))["total_amount"] == "correct"
    assert outcomes(truth, reading(total_amount=12.5))["total_amount"] == "correct", "an empty currency claims nothing"


def test_a_currency_that_is_not_printed_may_be_left_empty_or_known() -> None:
    truth = document(currency={"value": None, "alternatives": ["IDR"]})
    assert outcomes(truth, reading())["currency"] == "correctly_empty"
    assert outcomes(truth, reading(currency="IDR"))["currency"] == "correctly_empty"
    assert outcomes(truth, reading(currency="USD"))["currency"] == "invented"


def test_precision_and_recall() -> None:
    rows = [
        {"id": str(i), "outcome": o}
        for i, o in enumerate(["correct"] * 6 + ["wrong"] * 2 + ["missed"] * 2 + ["invented"] * 1)
    ]
    result = score.summarise(rows)
    assert (result["precision"], result["recall"]) == (round(6 / 9, 4), 0.6)
    assert result["precision_95"][0] < result["precision"] < result["precision_95"][1]


def test_line_items_match_once_each() -> None:
    truth = document(line_items={"value": [{"amount": 5.0}, {"amount": 5.0}, {"amount": 7.0}]})
    rows = score.score_fields(truth, reading(line_items=[{"amount": 5.0}, {"amount": 9.0}]))
    assert sorted(row["outcome"] for row in rows) == ["correct", "invented", "missed", "missed"]


def test_values_compare_by_meaning_not_by_style() -> None:
    assert judge("invoice_number", ["HP 7720-1185"], "HP77201185")["match"]
    assert not judge("invoice_number", ["HP 7720-1185"], "HP77201186")["match"]
    assert judge("vendor_name", ["Halden & Pryce LLC"], "HALDEN & PRYCE, LLC")["match"]
    assert judge("vendor_name", ["Halden & Pryce LLC"], "Halden & Pryce L.L.C.")["match"]
    assert not judge("vendor_name", ["Halden & Pryce LLC"], "Halden & Pryce LLC Portland")["match"]
    assert judge("vendor_name", ["Halden & Pryce LLC"], "Halden & Pryce LLC Portland")["close"]
    assert judge("payment_method", ["Visa"], "Credit card")["match"]
    assert not judge("payment_method", ["Cash"], "Visa")["match"]
    assert not judge("total_amount", [10.0], 100.0)["close"], "a number is never nearly right"


def test_arabic_text_normalisation() -> None:
    assert ocr_text("فَاتُورَة") == ocr_text("فاتورة"), "vowel marks carry no letters"
    assert ocr_text("کیف") == ocr_text("كيف"), "Persian forms of the same letters"
    assert ocr_text("١٢٣") == "123"
    assert ocr_text("أحمد") != ocr_text("احمد"), "a letter read wrongly must stay an error"
    assert ocr_text("أحمد", fold_arabic=True) == ocr_text("احمد", fold_arabic=True)


def test_edit_distance() -> None:
    assert edit_distance("kitten", "sitting") == 3
    assert edit_distance(["a", "b"], ["b"]) == 1
    assert edit_distance("", "abc") == 3


@pytest.mark.parametrize(
    ("name", "value", "evidence", "supported"),
    [
        ("total_amount", 1571.36, "Total due $1,571.36", True),
        ("total_amount", 1592.4, "Total TTC 1 592,40 €", True),
        ("total_amount", 1571.36, "Total due $1,471.36", False),
        ("tax_amount", 88.92, "GST 37.05 PST 51.87", True),
        ("invoice_date", "2026-03-04", "March 4, 2026", True),
        ("invoice_date", "2026-03-04", "March 5, 2026", False),
        ("invoice_number", "HP-20418", "Invoice number: HP-20418", True),
        ("vendor_name", "Halden", "Bill to Lumen", False),
    ],
)
def test_evidence_must_contain_the_value(name, value, evidence, supported) -> None:
    assert value_in_evidence(name, value, evidence) is supported


def test_clause_overlap() -> None:
    assert clause_overlap("renews automatically each year", "This agreement renews automatically each year.") == 1
    assert clause_overlap("renews automatically each year", "Either party may terminate") == 0


def test_label_dates_and_amounts() -> None:
    assert slash_date("5/8/14", "mdy") == "2014-05-08"
    assert slash_date("5/8/14", "dmy") == "2014-08-05"
    assert slash_date("31/31/2014", "dmy") is None
    assert [float(rupiah(text)) for text in ("60.000", "60,000", "60.000,00", "Rp 1.234.500")] == [
        60000,
        60000,
        60000,
        1234500,
    ]
    assert [float(pounds(text)) for text in ("1,134.21", "634,00", "EGP 20.50", "150.000")] == [1134.21, 634, 20.5, 150]


def test_confidence_reasons_are_recounted() -> None:
    good = reading(total_amount=1.0)
    bad = reading(total_amount=1.0)
    bad["fields"]["total_amount"]["confidence"] = 0.9
    rows = score.score_fields(document(total_amount={"value": 1.0}), good)
    assert score.confidence(rows, [good])["scores_that_do_not_match_their_reasons"] == 0
    assert score.confidence(rows, [bad])["scores_that_do_not_match_their_reasons"] == 1


def test_a_picture_that_was_not_read_counts_against_ocr() -> None:
    box = {"page": 1, "x": 0, "y": 0, "w": 1, "h": 1}
    truths = [
        Truth(name, "s", "test", "real_photo", "", None, "en", lines=[TextLine(1, "abcd", box)]) for name in ("a", "b")
    ]
    result = score.ocr_quality(truths, {"a": {"lines": [{"text": "abcd", "read": "abcd"}]}, "b": {"error": "no_text"}})
    assert (result["cer"], result["word_recall"], result["lines_not_found"]) == (0.5, 0.5, 0.5)


def test_classification_figures() -> None:
    truths = [
        Truth(str(i), "s", "test", "real_photo", "", kind, "en")
        for i, kind in enumerate(["invoice", "invoice", "receipt"])
    ]
    result = score.classification(
        truths,
        {"0": {"document_type": "invoice"}, "1": {"document_type": "receipt"}, "2": {"document_type": "receipt"}},
    )
    assert result["accuracy"] == round(2 / 3, 4)
    assert result["per_class"]["receipt"]["precision"] == 0.5
    assert result["confusion"]["invoice"] == {"invoice": 1, "receipt": 1}


def test_labelled_boxes_turn_with_the_page() -> None:
    class Page:
        width, height = 200.0, 100.0  # Upright. The photo itself was 100 wide and 200 high.

    class Content:
        page = staticmethod(lambda _number: Page)

    box = {"page": 1, "x": 0.0, "y": 0.0, "w": 0.1, "h": 0.2}
    turned = turn_boxes([box], [(90, 0.0)], Content)[0]
    assert {key: round(value, 6) for key, value in turned.items()} == {
        "page": 1,
        "x": 0.8,
        "y": 0.0,
        "w": 0.2,
        "h": 0.1,
    }
    assert turn_boxes([box], [(0, 0.0)], Content) == [box]


# ------------------------------------------------------ manifests and labels


@pytest.mark.parametrize("name", list(SOURCES))
def test_manifest(name) -> None:
    about = json.loads((MANIFESTS / f"{name}.json").read_text(encoding="utf-8"))
    assert about["licence"] and about["home"]
    assert about["category"] in CATEGORIES
    ids = [item["id"] for item in about["files"]]
    assert len(ids) == len(set(ids))
    assert all(len(item["sha256"]) == 64 for item in about["files"])
    contents = {}
    for item in about["files"]:
        contents.setdefault(item["sha256"], set()).add(item["split"])
    assert all(len(splits) == 1 for splits in contents.values()), "the same file is in both splits"


def test_no_layout_or_company_is_in_both_splits() -> None:
    from evaluation.sources.contracts import _company

    keys = {
        "fatura": lambda item: item["member"].split("_")[0],
        "cuad": lambda item: _company(item["member"].rsplit("/", 1)[-1]),
    }
    for name, key in keys.items():
        files = json.loads((MANIFESTS / f"{name}.json").read_text(encoding="utf-8"))["files"]
        groups = {split: {key(item) for item in files if item["split"] == split} for split in ("dev", "test")}
        assert not groups["dev"] & groups["test"], name


def test_ground_truth_examples_name_real_fields() -> None:
    from app.services.extraction.schema import schema_for

    examples = sorted(EXAMPLES.glob("*.json"))
    assert len(examples) == 8
    for path in examples:
        label = json.loads(path.read_text(encoding="utf-8"))
        known = {field.name for field in schema_for(label["document_type"]).fields}
        assert set(label["fields"]) <= known, path.name
