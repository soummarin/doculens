"""The comparison of classifiers must not let a method see what it is asked about."""

import numpy
import pytest

from evaluation import classify as c
from evaluation.truth import Truth


def reading(name: str, kind: str, source: str, split: str = "dev", group: str | None = None, **more) -> c.Reading:
    truth = Truth(name, source, split, "real_scan", f"{name}.pdf", kind, "en", group=group)
    return c.Reading(truth, more.get("text", f"{kind} text"), more.get("said", kind), more.get("unsure", False), 0.001)


def collection() -> list[c.Reading]:
    made = []
    for split in ("dev", "test"):
        for n in range(20):
            made += [
                reading(f"{split}-cord-{n}", "receipt", "cord", split),
                reading(f"{split}-coru-{n}", "receipt", "coru", split),
                reading(f"{split}-cuad-{n}", "contract", "cuad", split, f"company{n}"),
                reading(f"{split}-fatura-{n}", "invoice", "fatura", split, f"{split}-layout{n % 7}"),
            ]
    return [*made, *(reading(f"order-{n}", "purchase_order", "northwind", "dev", "northwind") for n in range(10))]


class Always:
    """Stands in for a trained model."""

    classes_ = numpy.array(["contract", "invoice", "receipt"])

    def __init__(self, kind: str) -> None:
        self.chances = numpy.array([[0.9 if name == kind else 0.05 for name in self.classes_]])

    def predict_proba(self, _texts):
        return self.chances


@pytest.mark.parametrize("name", c.SCENARIOS)
@pytest.mark.parametrize("split", ["dev", "test"])
def test_nothing_is_both_learned_and_asked(name: str, split: str) -> None:
    scenario, asked = c.SCENARIOS[name], []
    for learn, ask in c.rounds(collection(), scenario, split):
        assert all(item.truth.split == "dev" for item in learn)
        assert not {item.truth.id for item in learn} & {item.truth.id for item in ask}
        layouts = [{item.truth.group for item in part if item.truth.source == "fatura"} for part in (learn, ask)]
        assert not layouts[0] & layouts[1]
        assert scenario.unseen not in {item.truth.source for item in learn}
        asked += [item.truth for item in ask]
    assert len(asked) == len({truth.id for truth in asked}) == (80 if name == "same_sources" else 60)
    assert {truth.split for truth in asked} == {split}
    assert scenario.learned not in {truth.source for truth in asked}
    assert "purchase_order" not in {truth.document_type for truth in asked}


def test_the_hybrid_asks_the_model_only_when_the_rules_are_unsure() -> None:
    asked = [
        reading("sure", "contract", "cuad"),
        reading("unsure", "receipt", "cord", said="other", unsure=True),
        reading("blank", "receipt", "cord", text=None, said="not read"),
    ]
    found = c.answers(Always("receipt"), asked)
    said = {method: {name: item["document_type"] for name, item in found[method].items()} for method in c.METHODS}
    assert said == {
        "rules": {"sure": "contract", "unsure": "other", "blank": "not read"},
        "model": {"sure": "receipt", "unsure": "receipt", "blank": "not read"},
        "hybrid": {"sure": "contract", "unsure": "receipt", "blank": "not read"},
    }
    assert found["hybrid"]["unsure"]["seconds"] > found["hybrid"]["sure"]["seconds"]


def test_other_is_not_counted_as_a_wrong_type() -> None:
    truths = [reading(name, "receipt", "cord").truth for name in "abcd"]
    said = {
        n: {"document_type": k, "seconds": 0.002}
        for n, k in zip("abcd", ["receipt", "other", "invoice", "not read"], strict=True)
    }
    found = c.figures(truths, said)
    assert (found["wrong_type"], found["left_to_a_person"], found["right_by_source"]) == (1, 2, {"cord": [1, 4]})
    assert found["per_class"]["receipt"]["recall"] == 0.25 and found["median_ms"] == 2.0
    low, high = found["per_class"]["receipt"]["recall_95"]
    assert low < 0.25 < high


def test_mcnemar_against_known_values() -> None:
    truths = [reading(str(n), "receipt", "cord").truth for n in range(12)]
    right, wrong = {"document_type": "receipt"}, {"document_type": "other"}
    before = {str(n): right if n < 3 else wrong for n in range(12)}
    after = {str(n): right if n >= 2 else wrong for n in range(12)}
    # Nine gained and two lost: 2 * (1 + 11 + 55) / 2**11.
    assert c.mcnemar(truths, before, after) == {"gained": 9, "lost": 2, "p": 0.06543}
    assert c.mcnemar(truths, before, before) == {"gained": 0, "lost": 0, "p": 1.0}


def test_the_condition_for_a_change_needs_both_directions() -> None:
    def result(gained: int, p: float, wrong: int) -> dict:
        return {
            "rules": {"wrong_type": 1},
            "model": {"wrong_type": wrong},
            "against_rules": {"model": {"gained": gained, "lost": 0, "p": p}},
        }

    good = result(9, 0.004, 1)
    assert c.clearly_better({"cord_to_coru": good, "coru_to_cord": good}, "model")
    for bad in (result(3, 0.25, 1), result(9, 0.004, 2)):
        assert not c.clearly_better({"cord_to_coru": good, "coru_to_cord": bad}, "model")


def test_training_is_repeatable_and_ignores_numbers() -> None:
    pytest.importorskip("sklearn", reason="Optional: evaluation/requirements-classify.txt")
    words = {"receipt": "cash change till", "invoice": "invoice due bank", "contract": "agreement party shall"}
    known = [
        reading(f"{kind}-{n}", kind, source, text=f"{words[kind]} {1000 + n} shop{n}")
        for kind, source in (("receipt", "cord"), ("invoice", "fatura"), ("contract", "cuad"))
        for n in range(6)
    ]
    first, second = c.train(known), c.train(known)
    assert (first.predict_proba(["cash 1003"]) == second.predict_proba(["cash 1003"])).all()
    assert not any(any(sign.isdigit() for sign in word) for word in first[0].get_feature_names_out())
    strongest = c.strongest_words(first, known, 3)
    assert {item["word"] for item in strongest["receipt"]} == {"cash", "change", "till"}
    assert strongest["receipt"][0]["sources"] == {"cord": 1.0}


def test_a_model_that_always_says_receipt_does_not_replace_the_rules() -> None:
    found = c.compare(collection(), "test", teach=lambda _learn: Always("receipt"))
    assert found["clearly_better"] == {"model": False, "hybrid": False}
    crossed = found["scenarios"]["cord_to_coru"]
    assert crossed["rules"]["accuracy"] == 1.0 and crossed["model"]["wrong_type"] == 40
    assert crossed["certainty_on_unseen_receipts"] == [0.9, 0.9, 0.9]
