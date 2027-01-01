"""Why rules and not a model? Three ways to choose the type of a document, on the same text.

rules    The weighted cues that DocuLens uses.
model    TF-IDF and logistic regression, trained on development documents.
hybrid   The rules, and the model only where the rules call themselves unsure.

In these sources the type is nearly the same thing as the dataset: every contract comes from CUAD and most
invoices from FATURA. A model can look good because it recognises the dataset. Receipts come from two
unrelated sets, so the honest test is to learn receipts from one and to be asked about the other.

The condition for changing DocuLens was written before the first measurement. In both of those directions a
method must file more documents correctly than chance explains (exact McNemar test, p < 0.05), and it must
not put more documents under a wrong type. "Other" is not a wrong type: it asks a person.
"""

import collections
import hashlib
import math
import statistics
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from evaluation.score import classification, wilson
from evaluation.truth import Truth

SEED = 20270101
FOLDS = 5
SOURCES = ["cuad", "fatura", "digital", "cord", "coru", "northwind"]
# Ten purchase orders in one layout and no insurance claim at all: nothing can be concluded for these two.
SCORED = ("invoice", "receipt", "contract")
METHODS = ("rules", "model", "hybrid")
FORMS = "xfund-fr"


@dataclass(frozen=True)
class Scenario:
    title: str
    # Receipts of this source are kept out of training, and receipts of the other are not asked about.
    unseen: str | None = None
    learned: str | None = None


SCENARIOS = {
    "same_sources": Scenario("Receipts of both sets in training"),
    "cord_to_coru": Scenario("Learn receipts from CORD, be asked about CORU", unseen="coru", learned="cord"),
    "coru_to_cord": Scenario("Learn receipts from CORU, be asked about CORD", unseen="cord", learned="coru"),
}


@dataclass
class Reading:
    """A document after DocuLens has read it, and what the rules said. Every method starts from this."""

    truth: Truth
    text: str | None
    rules_type: str
    unsure: bool
    rules_seconds: float


def fold(truth: Truth) -> int:
    """Documents of one layout or one company always stay together, so none of them is ever half known."""
    return int(hashlib.sha256(f"{truth.source}/{truth.group or truth.id}".encode()).hexdigest(), 16) % FOLDS


def new_model() -> Any:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    # Only words: numbers would let the model learn the amounts and years of a dataset.
    words = TfidfVectorizer(token_pattern=r"[^\W\d_]{2,}", lowercase=True, sublinear_tf=True, min_df=2)
    # The strength of the regression is left at the library's default. On development documents 10 and 100 times
    # as much gave the same or slightly worse results.
    return make_pipeline(words, LogisticRegression(class_weight="balanced", max_iter=2000, random_state=SEED))


def train(readings: Iterable[Reading]) -> Any:
    known = [item for item in readings if item.text]
    return new_model().fit([item.text for item in known], [item.truth.document_type for item in known])


def rounds(readings: list[Reading], scenario: Scenario, split: str) -> list[tuple[list[Reading], list[Reading]]]:
    """Pairs of (documents to learn from, documents to ask about). Test documents are never learned from."""
    learn = [item for item in readings if item.truth.split == "dev" and item.truth.source != scenario.unseen]
    ask = [
        item
        for item in readings
        if item.truth.split == split and item.truth.document_type in SCORED and item.truth.source != scenario.learned
    ]
    if split == "test":
        return [(learn, ask)]
    return [
        ([item for item in learn if fold(item.truth) != n], [item for item in ask if fold(item.truth) == n])
        for n in range(FOLDS)
    ]


def answers(model: Any, readings: list[Reading]) -> dict[str, dict[str, dict]]:
    """What each method says about each document, with the time it took after the text was read."""
    found: dict[str, dict[str, dict]] = {name: {} for name in METHODS}
    for item in readings:
        rules = {"document_type": item.rules_type, "seconds": item.rules_seconds}
        if item.text is None:  # Nothing could be read, so no method can say anything.
            for name in METHODS:
                found[name][item.truth.id] = {"document_type": "not read", "seconds": 0.0}
            continue
        started = time.perf_counter()
        chances = model.predict_proba([item.text])[0]
        says = str(model.classes_[chances.argmax()])
        seconds = time.perf_counter() - started
        found["rules"][item.truth.id] = rules
        found["model"][item.truth.id] = {"document_type": says, "seconds": seconds, "certainty": float(chances.max())}
        found["hybrid"][item.truth.id] = (
            {"document_type": says, "seconds": item.rules_seconds + seconds} if item.unsure else rules
        )
    return found


def figures(truths: list[Truth], said: dict[str, dict]) -> dict:
    """Precision, recall and F1 with their ranges, and how the mistakes divide into wrong types and "other"."""
    result = classification(truths, said)
    for kind, row in result["per_class"].items():
        right = result["confusion"][kind].get(kind, 0)
        claimed = sum(row.get(kind, 0) for row in result["confusion"].values())
        row["precision_95"], row["recall_95"] = (wilson(right, claimed), wilson(right, row["documents"]))
    wrong = [
        truth for truth in truths if said[truth.id]["document_type"] not in {truth.document_type, "other", "not read"}
    ]
    by_source = collections.defaultdict(list)
    for truth in truths:
        by_source[truth.source].append(said[truth.id]["document_type"] == truth.document_type)
    return result | {
        "wrong_type": len(wrong),
        "left_to_a_person": sum(said[truth.id]["document_type"] in {"other", "not read"} for truth in truths),
        "right_by_source": {name: [sum(hits), len(hits)] for name, hits in sorted(by_source.items())},
        "median_ms": round(1000 * statistics.median(item["seconds"] for item in said.values()), 3),
    }


def certainty(said: Iterable[dict]) -> list[float]:
    """Lower quartile, median and upper quartile of how sure the model says it is."""
    return [round(value, 2) for value in statistics.quantiles([item["certainty"] for item in said], n=4)]


def mcnemar(truths: list[Truth], before: dict[str, dict], after: dict[str, dict]) -> dict:
    """Could the difference between two methods on the same documents be chance? Exact two-sided test."""
    gained = lost = 0
    for truth in truths:
        was, now = (said[truth.id]["document_type"] == truth.document_type for said in (before, after))
        gained += now and not was
        lost += was and not now
    changed = gained + lost
    tail = sum(math.comb(changed, k) for k in range(min(gained, lost) + 1)) / 2**changed
    return {"gained": gained, "lost": lost, "p": round(min(1.0, 2 * tail), 5)}


def clearly_better(results: dict[str, dict], method: str) -> bool:
    """The condition from the top of this file."""
    return all(
        results[name]["against_rules"][method]["gained"] > results[name]["against_rules"][method]["lost"]
        and results[name]["against_rules"][method]["p"] < 0.05
        and results[name][method]["wrong_type"] <= results[name]["rules"]["wrong_type"]
        for name in ("cord_to_coru", "coru_to_cord")
    )


def compare(readings: list[Reading], split: str, teach: Callable[[list[Reading]], Any] = train) -> dict:
    results, mistakes = {}, {}
    for name, scenario in SCENARIOS.items():
        said: dict[str, dict[str, dict]] = {method: {} for method in METHODS}
        truths: list[Truth] = []
        for learn, ask in rounds(readings, scenario, split):
            if not ask:
                continue
            truths += [item.truth for item in ask]
            for method, found in answers(teach(learn), ask).items():
                said[method] |= found
        results[name] = {"title": scenario.title} | {method: figures(truths, said[method]) for method in METHODS}
        results[name]["against_rules"] = {
            method: mcnemar(truths, said["rules"], said[method]) for method in ("model", "hybrid")
        }
        if scenario.unseen:
            results[name]["certainty_on_unseen_receipts"] = certainty(
                said["model"][truth.id]
                for truth in truths
                if truth.source == scenario.unseen and "certainty" in said["model"][truth.id]
            )
        mistakes[name] = {
            method: [
                {"id": truth.id, "true": truth.document_type, "said": said[method][truth.id]["document_type"]}
                for truth in truths
                if said[method][truth.id]["document_type"] != truth.document_type
            ]
            for method in METHODS
        }
    return {
        "scenarios": results,
        "mistakes": mistakes,
        "clearly_better": {method: clearly_better(results, method) for method in ("model", "hybrid")},
    }


def strongest_words(model: Any, readings: list[Reading], count: int = 15) -> dict[str, list[dict]]:
    """The words that speak most for each type, and in what share of each source's documents they occur."""
    vectorizer, regression = model[0], model[-1]
    names, split_words = vectorizer.get_feature_names_out(), vectorizer.build_analyzer()
    seen = collections.defaultdict(list)
    for item in readings:
        if item.text and item.truth.split == "dev":
            seen[item.truth.source].append(set(split_words(item.text)))
    return {
        str(kind): [
            {
                "word": str(names[index]),
                "weight": round(float(weights[index]), 2),
                "sources": {
                    source: share
                    for source, documents in sorted(seen.items())
                    if (share := round(sum(names[index] in words for words in documents) / len(documents), 2))
                },
            }
            for index in weights.argsort()[::-1][:count]
        ]
        for kind, weights in zip(regression.classes_, regression.coef_, strict=True)
    }


def unknown_kinds(model: Any, forms: list[Reading]) -> dict[str, Any]:
    """Forms that are none of the five types. The right answer is "other", and then a person decides."""
    said = answers(model, forms)
    counts = {
        method: dict(collections.Counter(item["document_type"] for item in found.values()).most_common())
        for method, found in said.items()
    }
    return counts | {"certainty": certainty(item for item in said["model"].values() if "certainty" in item)}
