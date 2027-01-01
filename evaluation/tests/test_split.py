"""Composed files must be what they say they are, or their scores mean nothing."""

import itertools

import pytest

from app.services.layout import Page
from evaluation import split as s
from evaluation.truth import Truth


def document(name: str, kind: str, count: int = 1, source: str = "made", group: str | None = None):
    truth = Truth(name, source, "dev", "real_scan", f"{name}.pdf", kind, "en", group=group)
    return truth, [Page(n + 1, 600, 800, [], method="native") for n in range(count)]


def collection():
    return [document(f"{kind}-{n}", kind, 1 + n % 3) for kind in ("contract", "invoice", "receipt") for n in range(9)]


def test_pages_are_numbered_again_and_the_originals_stay():
    first, second = document("a", "contract", 3), document("b", "invoice", 2)
    file = s.join("mixed", [first, second])
    assert [page.number for page in file.pages] == [1, 2, 3, 4, 5]
    assert file.starts == {4}
    assert [page.number for page in second[1]] == [1, 2]


def test_the_same_seed_gives_the_same_files():
    first, again, other = (s.compose(collection(), seed) for seed in (1, 1, 2))
    assert [file.parts for file in first] == [file.parts for file in again] != [file.parts for file in other]


def test_each_kind_is_what_its_name_says():
    types = {truth.id: truth.document_type for truth, _ in collection()}
    for file in s.compose(collection()):
        kinds = [types[name] for name in file.parts]
        assert len(set(file.parts)) == len(file.parts) == len(file.starts) + 1
        if file.kind == "single":
            assert len(kinds) == 1
        elif file.kind == "alike":
            assert len(kinds) >= 2 and len(set(kinds)) == 1
        else:
            assert len(kinds) >= 2 and all(a != b for a, b in itertools.pairwise(kinds))


def test_long_documents_are_left_out():
    files = s.compose([*collection(), document("long", "contract", s.LONGEST + 1)])
    assert all("long" not in file.parts for file in files)


def test_one_layout_is_never_in_both_halves():
    assert len({s.half(document(f"d{n}", "invoice", group="layout 7")[0]) for n in range(20)}) == 1
    assert {s.half(document(f"d{n}", "invoice")[0]) for n in range(40)} == {"written_with", "only_counted"}


def test_scores():
    files = [
        s.join("mixed", [document("a", "contract", 2), document("b", "invoice")]),
        s.join("single", [document("c", "contract", 2)]),
    ]
    row = s.score(files, [{2, 3}, set()])
    assert (row["right"], row["suggested"], row["split_points"]) == (1, 2, 1)
    assert (row["precision"], row["recall"], row["perfect"]) == (0.5, 1.0, 1)
    assert row["f1"] == pytest.approx(2 / 3, abs=1e-4)
    never = s.score(files, [s.METHODS["never"](file.pages) for file in files])
    assert (never["precision"], never["recall"], never["f1"], never["perfect"]) == (None, 0.0, 0.0, 1)
    assert s.METHODS["every_page"](files[0].pages) == {2, 3}


def test_missed_starts_are_counted_for_the_document_that_begins():
    file = s.join("mixed", [document("a", "contract", 2), document("b", "invoice"), document("c", "receipt")])
    types = {"a": "contract", "b": "invoice", "c": "receipt"}
    assert s.missed([file], [{3}], types) == {"invoice": [0, 1], "receipt": [1, 1]}
