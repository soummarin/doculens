"""Writes the results of one run: JSON for programs, CSV for spreadsheets, and a short summary to the screen."""

import csv
import json
from pathlib import Path

from evaluation import score
from evaluation.truth import Truth


def figures(truths: list[Truth], predictions: list[dict]) -> tuple[dict, list[dict]]:
    by_id = {item["id"]: item for item in predictions}
    rows = [row for item in truths if item.id in by_id for row in score.score_fields(item, by_id[item.id])]
    sources: dict[str, list[Truth]] = {}
    for item in truths:
        sources.setdefault(item.source, []).append(item)
    result = {
        "fields_by_source": score.grouped(rows, "source"),
        "fields_by_source_and_field": score.grouped(rows, "source", "field"),
        "fields_by_category_and_type": score.grouped(rows, "category", "document_type"),
        "fields_by_source_and_language": score.grouped(rows, "source", "language"),
        "classification_by_category": {},
        "ocr_by_source_and_language": {},
        "confidence_by_category": {},
        "seconds_by_source": {},
        "not_read": {item["id"]: item["error"] for item in predictions if "error" in item},
    }
    categories = sorted({item.category for item in truths})
    for category in categories:
        members = [item for item in truths if item.category == category]
        ids = {item.id for item in members}
        found = score.classification(members, by_id)
        if found:
            result["classification_by_category"][category] = found
        inside = [row for row in rows if row["id"] in ids]
        if inside:
            result["confidence_by_category"][category] = score.confidence(
                inside, [item for item in predictions if item["id"] in ids]
            )
    for name, members in sources.items():
        for language in sorted({str(item.language) for item in members}):
            found = score.ocr_quality([item for item in members if str(item.language) == language], by_id)
            if found:
                result["ocr_by_source_and_language"][f"{name} | {language}"] = found
        read = [by_id[item.id] for item in members if "seconds" in by_id.get(item.id, {})]
        if read:
            result["seconds_by_source"][name] = {
                "read": score.spread([item["seconds"]["read"] for item in read]),
                "extract": score.spread([item["seconds"]["extract"] for item in read]),
                "per_page": score.spread([sum(item["seconds"].values()) / len(item["pages"]) for item in read]),
            }
    return result, rows


COLUMNS = ["id", "source", "split", "category", "document_type", "predicted_type", "language", "field", "outcome",
           "truth", "predicted", "confidence", "method", "exact", "close", "supported", "page_ok", "inside", "iou"]  # fmt: skip
# Values printed on other people's invoices are not copied into the repository. Outcomes are.
PRIVATE_SOURCES = {"digital"}


def write_figures(
    target: Path, environment: dict, result: dict, rows: list[dict], *, public_only: bool = False
) -> None:
    """``target`` has no suffix: a .json and a .csv file are written."""
    target.with_suffix(".json").write_text(
        json.dumps({"environment": environment} | result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with target.with_suffix(".csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, COLUMNS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            hide = public_only and row["source"] in PRIVATE_SOURCES
            writer.writerow(row | {"truth": "(withheld)", "predicted": "(withheld)"} if hide else row)


def write_run(folder: Path, truths, predictions, environment: dict, *, show_errors: bool) -> None:
    result, rows = figures(truths, predictions)
    write_figures(folder / "results", environment, result, rows)
    percent = lambda value: "    -" if value is None else f"{100 * value:5.1f}"  # noqa: E731
    print(
        f"\n{'fields':34}{'docs':>5}{'prec':>7}{'recall':>7}{'F1':>7}{'close':>7}{'evid.':>7}{'placed':>7}{'invented':>9}"
    )
    for name, item in result["fields_by_source_and_field"].items():
        cells = [
            item[key]
            for key in ("precision", "recall", "f1", "close_recall", "evidence_supports_value", "evidence_placed")
        ]
        print(
            f"{name:34}{item['documents']:5}"
            + "".join(f"{percent(cell):>7}" for cell in cells)
            + f"{item['invented']:9}"
        )
    for name, item in result["classification_by_category"].items():
        print(f"type, {name}: {percent(item['accuracy'])}% of {item['documents']}  {item['confusion']}")
    for name, item in result["ocr_by_source_and_language"].items():
        print(
            f"OCR, {name}: CER {percent(item['cer'])}  WER {percent(item['wer'])}  words found {percent(item['word_recall'])}  lines {item['lines']}"
        )
    if result["not_read"]:
        print("not read:", result["not_read"])
    if show_errors:
        for row in rows:
            if row["outcome"] in {"wrong", "missed", "invented"}:
                print(
                    f"{row['id']:18} {row['field']:18} {row['outcome']:9} {str(row['truth'])[:60]!r:62} {str(row['predicted'])[:60]!r}"
                )
