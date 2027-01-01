"""Where does a new document start in a scan that holds several?

There is no public set of such scans with a clear licence. So files are composed here: development documents
are read by DocuLens, and their pages are put one after the other. **These composed files are easier than real
scans.** Pages of different datasets differ in ways the pages of one scanner do not, and apart from the contracts
every document in them has a single page.

The documents are divided in two halves before anything is joined. The rules in ``services/splitting.py`` were
written by looking at files made from the first half. The second half was only counted.
"""

import copy
import hashlib
import random
import time
from collections.abc import Callable
from dataclasses import dataclass

from app.services.splitting import suggest_splits
from evaluation.score import ratio, wilson
from evaluation.truth import Truth

SEED = 20270101
FILES_OF_EACH_KIND = 40
# Long contracts would fill the files with pages on which nothing can go wrong.
LONGEST = 12
KINDS = {
    "single": "One document, nothing to split",
    "mixed": "2 to 5 documents of different types",
    "alike": "2 to 5 documents of the same type",
}


@dataclass
class Composed:
    """Several read documents as one file. ``starts`` are the pages, after the first, where one begins."""

    kind: str
    parts: list[str]
    pages: list
    starts: set[int]


def half(truth: Truth) -> str:
    """Layouts and companies stay together. Not the folds of classify.py, so the two do not depend on each other."""
    digest = hashlib.sha256(f"half/{truth.source}/{truth.group or truth.id}".encode()).hexdigest()
    return "written_with" if int(digest, 16) % 2 else "only_counted"


def join(kind: str, documents: list[tuple[Truth, list]]) -> Composed:
    pages, starts = [], set()
    for _, own in documents:
        if pages:
            starts.add(len(pages) + 1)
        for page in own:
            page = copy.copy(page)
            page.number = len(pages) + 1
            pages.append(page)
    return Composed(kind, [truth.id for truth, _ in documents], pages, starts)


def compose(documents: list[tuple[Truth, list]], seed: int = SEED) -> list[Composed]:
    chance = random.Random(seed)
    by_type: dict[str, list[tuple[Truth, list]]] = {}
    for truth, pages in sorted(documents, key=lambda item: item[0].id):
        if len(pages) <= LONGEST:
            by_type.setdefault(truth.document_type, []).append((truth, pages))
    types, files = sorted(by_type), []
    for kind in KINDS:
        for _ in range(FILES_OF_EACH_KIND):
            count = 1 if kind == "single" else chance.randint(2, 5)
            if kind == "alike":
                chosen = chance.sample(by_type[chance.choice(types)], count)
            else:
                # Two neighbours are never of the same type.
                row: list[str] = []
                while len(row) < count:
                    row.append(chance.choice([name for name in types if name != (row or [None])[-1]]))
                chosen = []
                for name in row:
                    left = [item for item in by_type[name] if all(item[0].id != other.id for other, _ in chosen)]
                    chosen.append(chance.choice(left))
            files.append(join(kind, chosen))
    return files


def score(files: list[Composed], found: list[set[int]]) -> dict:
    right = sum(len(said & file.starts) for file, said in zip(files, found, strict=True))
    said, there = sum(map(len, found)), sum(len(file.starts) for file in files)
    perfect = sum(said == file.starts for file, said in zip(files, found, strict=True))
    precision, recall = ratio(right, said), ratio(right, there)
    return {
        "files": len(files),
        "pages": sum(len(file.pages) for file in files),
        "split_points": there,
        "suggested": said,
        "right": right,
        "precision": precision,
        "precision_95": wilson(right, said),
        "recall": recall,
        "recall_95": wilson(right, there),
        "f1": ratio(2 * right, said + there),
        "perfect": perfect,
        "perfect_share": ratio(perfect, len(files)),
        "perfect_95": wilson(perfect, len(files)),
    }


def _one_scanner(pages: list) -> list:
    """The same pages, all with one shape, so that the shape gives nothing away."""
    flat = [copy.copy(page) for page in pages]
    for page in flat:
        page.width = page.height
    return flat


def _starts(pages: list) -> set[int]:
    return {point.page for point in suggest_splits(pages)}


METHODS: dict[str, Callable[[list], set[int]]] = {
    "never": lambda pages: set(),
    "every_page": lambda pages: set(range(2, len(pages) + 1)),
    "signals": _starts,
    "signals_without_shape": lambda pages: _starts(_one_scanner(pages)),
}


def missed(files: list[Composed], found: list[set[int]], types: dict[str, str]) -> dict[str, list[int]]:
    """For each type: how many starts of such a document were missed, and how many there were."""
    counts: dict[str, list[int]] = {}
    for file, said in zip(files, found, strict=True):
        for page, name in zip(sorted(file.starts), file.parts[1:], strict=True):
            row = counts.setdefault(types[name], [0, 0])
            row[0] += page not in said
            row[1] += 1
    return dict(sorted(counts.items()))


def real_files(documents: list[tuple[Truth, list]]) -> dict:
    """Real documents of several pages, as they were published. Every suggestion in them is a false one."""
    found = [(pages, _starts(pages)) for _, pages in documents if len(pages) > 1]
    untouched = sum(not starts for _, starts in found)
    return {
        "documents": len(found),
        "pages": sum(len(pages) for pages, _ in found),
        "false_suggestions": sum(len(starts) for _, starts in found),
        "without_false_suggestion": untouched,
        "without_false_suggestion_95": wilson(untouched, len(found)),
    }


def compare(documents: list[tuple[Truth, list]], seed: int = SEED) -> dict:
    results = {}
    types = {truth.id: truth.document_type for truth, _ in documents}
    for name in ("written_with", "only_counted"):
        chosen = [item for item in documents if half(item[0]) == name]
        files = compose(chosen, seed)
        started = time.perf_counter()
        found = {"signals": [METHODS["signals"](file.pages) for file in files]}
        seconds = time.perf_counter() - started
        for method, run in METHODS.items():
            found.setdefault(method, [run(file.pages) for file in files])
        groups = {"all": [*range(len(files))]} | {
            kind: [n for n, file in enumerate(files) if file.kind == kind] for kind in KINDS
        }
        results[name] = {
            "documents": len(chosen),
            "groups": {
                group: {
                    method: score([files[n] for n in numbers], [found[method][n] for n in numbers])
                    for method in METHODS
                }
                for group, numbers in groups.items()
            },
            "missed_by_type": missed(files, found["signals"], types),
            "real_files": real_files(chosen),
            "ms_per_page": round(1000 * seconds / sum(len(file.pages) for file in files), 2),
        }
    return results
