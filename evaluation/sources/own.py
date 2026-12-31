"""The eight fictional documents that ship with DocuLens, with labels written from their generator."""

import json

from evaluation.paths import EXAMPLES, PROJECT
from evaluation.sources.base import Source
from evaluation.truth import TrueField, Truth


def select() -> list[dict]:
    return [{"id": path.stem, "split": "dev"} for path in sorted(EXAMPLES.glob("*.json"))]


def download(entries: list[dict]):
    for entry in entries:
        label = json.loads((EXAMPLES / f"{entry['id']}.json").read_text(encoding="utf-8"))
        yield entry, (PROJECT / "samples" / "documents" / label["file"]).read_bytes(), label


def convert(entry: dict, label: dict) -> Truth:
    return Truth(
        id=entry["id"],
        source="samples",
        split="dev",
        category="own_synthetic",
        file=entry["file"],
        document_type=label["document_type"],
        language=label["language"],
        fields={name: TrueField(**value) for name, value in label["fields"].items()},
        pages=label["pages"],
        provenance=label["provenance"],
    )


SAMPLES = Source(
    name="samples",
    title="DocuLens samples",
    category="own_synthetic",
    licence="Part of this repository",
    licence_url="",
    home="samples/generate.py",
    notes="DocuLens was built with these documents, so they say nothing about new ones.",
    select=select,
    download=download,
    convert=convert,
)
