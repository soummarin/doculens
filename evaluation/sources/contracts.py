"""CUAD: 510 real commercial contracts filed with the US SEC, labelled by lawyers."""

import csv
import io
import json
import re

from evaluation.remote import remote_zip
from evaluation.sources.base import Source, pick, slash_date
from evaluation.truth import TrueField, Truth

URL = "https://zenodo.org/api/records/4595826/files/CUAD_v1.zip/content"
DEV, TEST = 40, 80


def _company(name: str) -> str:
    return re.split(r"[_ ]", name.lower())[0]


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower().removesuffix(".pdf"))


def select() -> list[dict]:
    archive = remote_zip(URL)
    labelled = {_key(row["Filename"]) for row in _labels(archive)}
    members = {
        info.filename.rsplit("/", 1)[-1]: info.filename
        for info in archive.infolist()
        if info.filename.lower().endswith(".pdf") and _key(info.filename.rsplit("/", 1)[-1]) in labelled
    }
    # One contract per company, so no company is in both splits.
    first: dict[str, str] = {}
    for name in pick(members, len(members), "cuad"):
        first.setdefault(_company(name), name)
    chosen = pick(first.values(), DEV + TEST, "cuad-split")
    return [
        {"id": f"cuad-{i:03}", "member": members[name], "split": "dev" if i < DEV else "test"}
        for i, name in enumerate(chosen)
    ]


def _labels(archive) -> list[dict]:
    with archive.open("CUAD_v1/master_clauses.csv") as raw:
        return list(csv.DictReader(io.TextIOWrapper(raw, "utf-8")))


def download(entries: list[dict]):
    archive = remote_zip(URL)
    labels = {_key(row["Filename"]): row for row in _labels(archive)}
    for entry in entries:
        yield entry, archive.read(entry["member"]), labels[_key(entry["member"].rsplit("/", 1)[-1])]


def _quotes(cell: str) -> list[str]:
    try:
        return [str(item) for item in json.loads(cell)]
    except ValueError:
        found = re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", cell)
        return [a or b for a, b in found]


def _date(row: dict, name: str) -> str | None:
    return slash_date(row[f"{name}-Answer"], "mdy")


def convert(entry: dict, row: dict) -> Truth:
    fields: dict[str, TrueField] = {}
    title = row["Document Name-Answer"].strip()
    if title:
        fields["contract_title"] = TrueField(title, title)
    # 'Birch First Global Investments Inc. ("Company"); Mount Knowledge Holdings Inc. ("MA")'
    names = [re.sub(r"\s*[(\[].*?[)\]]", "", part).strip(" ,;.\u00a0") for part in row["Parties-Answer"].split(";")]
    names = [re.sub(r"\s+", " ", name) for name in names if len(name) > 2]
    if names:
        fields["parties"] = TrueField(names, row["Parties-Answer"])

    effective, agreed = _date(row, "Effective Date"), _date(row, "Agreement Date")
    if effective:
        fields["effective_date"] = TrueField(effective, row["Effective Date-Answer"], [agreed] if agreed else [])
    elif not row["Effective Date-Answer"].strip() and not agreed:
        fields["effective_date"] = TrueField(None)
    # Otherwise only an agreement date is labelled. Whether that counts as effective is a legal
    # question the annotators left open, so it is not scored.

    end = _date(row, "Expiration Date")
    quotes = _quotes(row["Expiration Date"])
    if end:
        # Many end dates were worked out by the annotators ("five years from..."). DocuLens only
        # reports what is written, so only written dates are scored.
        year, month, day = (int(part) for part in end.split("-"))
        months = [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ]
        text = " ".join(quotes).lower()
        named = str(year) in text and months[month - 1][:3] in text and re.search(rf"\b{day}(?:st|nd|rd|th)?\b", text)
        numeric = re.search(rf"\b0?{month}/0?{day}/(?:{year}|{year % 100:02})\b", text)
        if named or numeric:
            fields["end_date"] = TrueField(end, row["Expiration Date-Answer"], evidence=quotes[0] if quotes else None)
    elif not quotes:
        fields["end_date"] = TrueField(None)

    renewal = _quotes(row["Renewal Term"])
    fields["renewal_terms"] = TrueField(" ".join(renewal) or None, row["Renewal Term-Answer"] or None)
    return Truth(
        id=entry["id"],
        source="cuad",
        split=entry["split"],
        category="real_digital",
        file=entry["file"],
        document_type="contract",
        language="en",
        fields=fields,
        group=_company(entry["member"].rsplit("/", 1)[-1]),
        provenance="CUAD v1 master_clauses.csv, annotated by law students and lawyers of The Atticus Project",
    )


CUAD = Source(
    name="cuad",
    title="CUAD v1 (contracts)",
    category="real_digital",
    licence="CC BY 4.0",
    licence_url="https://creativecommons.org/licenses/by/4.0/",
    home="https://zenodo.org/records/4595826",
    citation="Hendrycks, Burns, Chen, Ball. CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review. 2021.",
    select=select,
    download=download,
    convert=convert,
)
