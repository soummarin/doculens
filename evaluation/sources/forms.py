"""XFUND, French part: real forms that were printed, filled in and scanned."""

import json

from evaluation.remote import fetch, fetch_json, remote_zip
from evaluation.sources.base import Source, pick, unit_box
from evaluation.truth import TextLine, Truth

BASE = "https://github.com/doc-analysis/XFUND/releases/download/v1.0"
DEV = 15


def select() -> list[dict]:
    names = [item["id"] for item in fetch_json(f"{BASE}/fr.val.json")["documents"]]
    order = pick(names, len(names), "xfund")
    return [
        {"id": f"xfund-{name}", "member": name, "split": "dev" if i < DEV else "test"} for i, name in enumerate(order)
    ]


def download(entries: list[dict]):
    labels = {item["id"]: item for item in json.loads(fetch(f"{BASE}/fr.val.json"))["documents"]}
    archive = remote_zip(f"{BASE}/fr.val.zip")
    members = {info.filename.rsplit("/", 1)[-1]: info.filename for info in archive.infolist()}
    for entry in entries:
        label = labels[entry["member"]]
        yield entry, archive.read(members[label["img"]["fname"]]), label


def convert(entry: dict, data: dict) -> Truth:
    width, height = data["img"]["width"], data["img"]["height"]
    return Truth(
        id=entry["id"],
        source="xfund-fr",
        split=entry["split"],
        category="real_scan",
        file=entry["file"],
        document_type=None,
        language="fr",
        lines=[
            TextLine(1, item["text"], unit_box(*item["box"], width, height))
            for item in data["document"]
            if item["text"].strip()
        ],
        provenance="XFUND French validation set, human transcription",
    )


XFUND = Source(
    name="xfund-fr",
    title="XFUND (scanned French forms)",
    category="real_scan",
    licence="CC BY-NC-SA 4.0 (not for commercial use)",
    licence_url="https://creativecommons.org/licenses/by-nc-sa/4.0/",
    home="https://github.com/doc-analysis/XFUND",
    citation="Xu et al. XFUND: A Benchmark Dataset for Multilingual Visually Rich Form Understanding. 2022.",
    notes="Used for measurement only. Leave it out (--skip xfund-fr) if you use this benchmark commercially.",
    select=select,
    download=download,
    convert=convert,
    redistributable=False,
    measures=("ocr",),
)
