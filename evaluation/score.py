"""Turns predictions and labels into figures. No figure here mixes two categories of documents."""

import collections
import math
import statistics

from evaluation.normalise import edit_distance, judge, name_key, ocr_text, value_in_evidence
from evaluation.truth import Truth

TYPES = ["invoice", "receipt", "purchase_order", "contract", "insurance_claim", "other"]


def ratio(part: float, whole: float) -> float | None:
    return round(part / whole, 4) if whole else None


def wilson(part: int, whole: int) -> list[float] | None:
    """95% interval for a proportion. With few documents it is wide, and that is the point of showing it."""
    if not whole:
        return None
    z, p = 1.96, part / whole
    centre = (p + z * z / (2 * whole)) / (1 + z * z / whole)
    margin = z * math.sqrt(p * (1 - p) / whole + z * z / (4 * whole * whole)) / (1 + z * z / whole)
    return [round(max(0.0, centre - margin), 4), round(min(1.0, centre + margin), 4)]


# ------------------------------------------------------------------ fields


def score_fields(truth: Truth, prediction: dict) -> list[dict]:
    """One row for every labelled field: what was expected, what was read, and which of five outcomes it is."""
    found = prediction.get("fields", {})
    read_currency = (found.get("currency") or {}).get("value")
    true_currency = truth.fields["currency"].value if "currency" in truth.fields else None
    rows = []
    for name, answer in truth.fields.items():
        item = found.get(name)
        value = item["value"] if item else None
        base = {
            "id": truth.id,
            "source": truth.source,
            "split": truth.split,
            "category": truth.category,
            "document_type": truth.document_type,
            "predicted_type": prediction.get("document_type"),
            "language": truth.language,
            "field": name,
            "truth": answer.value,
            "predicted": value,
            "confidence": item["confidence"] if item else None,
            "method": item["method"] if item else None,
        }
        if name == "line_items":
            rows += _line_items(base, answer.value, value)
            continue
        if name == "parties":
            rows += _parties(base, answer.value, value)
            continue
        if answer.value is None:
            accepted = value is None or value in answer.alternatives
            rows.append(base | {"outcome": "correctly_empty" if accepted else "invented"})
            continue
        if value is None:
            rows.append(base | {"outcome": "missed"})
            continue
        verdict = judge(name, [answer.value, *answer.alternatives], value)
        wrong_currency = (
            name in {"subtotal", "tax_amount", "total_amount", "contract_value", "claimed_amount"}
            and true_currency
            and read_currency
            and read_currency != true_currency
        )
        if wrong_currency:
            verdict = dict.fromkeys(verdict, False)  # The right number of the wrong money is wrong.
        rows.append(
            base
            | verdict
            | {
                "outcome": "correct" if verdict["match"] else "wrong",
                "wrong_currency": bool(wrong_currency),
                "supported": value_in_evidence(name, value, item["evidence"] or ""),
                **_place(answer, item, prediction["true_boxes"].get(name)),
            }
        )
    return rows


def _line_items(base: dict, truth: list | None, value: list | None) -> list[dict]:
    """Rows are matched by their amount. Each labelled row counts once."""
    wanted = collections.Counter(round(item["amount"], 2) for item in truth or [])
    read = collections.Counter(round(item["amount"], 2) for item in value or [] if item.get("amount") is not None)
    hit = sum((wanted & read).values())
    base = base | {"field": "line_items (rows)", "truth": None, "predicted": None, "confidence": None}
    return (
        [base | {"outcome": "correct", "match": True, "exact": True, "close": True}] * hit
        + [base | {"outcome": "missed"}] * (sum(wanted.values()) - hit)
        + [base | {"outcome": "invented"}] * (sum(read.values()) - hit)
    )


def _parties(base: dict, truth: list[str], value: list[str] | None) -> list[dict]:
    base = base | {"field": "parties (names)"}
    rows, left = [], list(value or [])
    for name in truth:
        verdicts = [(judge("name", [name], other), other) for other in left]
        best = max(verdicts, key=lambda pair: (pair[0]["match"], pair[0]["close"]), default=None)
        if best and best[0]["close"]:
            left.remove(best[1])
            rows.append(
                base
                | best[0]
                | {"outcome": "correct" if best[0]["match"] else "wrong", "truth": name, "predicted": best[1]}
            )
        else:
            rows.append(base | {"outcome": "missed", "truth": name, "predicted": None})
    return rows + [base | {"outcome": "invented", "truth": None, "predicted": other} for other in left]


def _place(answer, item: dict, true_boxes: list[dict] | None) -> dict:
    """Does DocuLens point at the place the annotators marked?"""
    result = {"page_ok": item["page"] == answer.page if answer.page else None}
    boxes = [box for box in item["boxes"] or [] if box.get("role") != "label"]
    if not true_boxes or not boxes:
        return result
    covered = sum(_overlap(box, true_boxes) for box in boxes)
    area = sum(box["w"] * box["h"] for box in boxes)
    whole = sum(box["w"] * box["h"] for box in true_boxes)
    return result | {
        "inside": round(covered / area, 3) if area else None,
        "iou": round(covered / (area + whole - covered), 3) if area + whole > covered else None,
    }


def _overlap(box: dict, others: list[dict]) -> float:
    total = 0.0
    for other in others:
        if other["page"] != box["page"]:
            continue
        width = min(box["x"] + box["w"], other["x"] + other["w"]) - max(box["x"], other["x"])
        height = min(box["y"] + box["h"], other["y"] + other["h"]) - max(box["y"], other["y"])
        total += max(0.0, width) * max(0.0, height)
    return min(total, box["w"] * box["h"])


def summarise(rows: list[dict]) -> dict:
    """Precision: how much of what was read is right. Recall: how much of what is printed was read rightly."""
    count = collections.Counter(row["outcome"] for row in rows)
    correct, wrong, missed, invented = (count[key] for key in ("correct", "wrong", "missed", "invented"))
    read, printed = correct + wrong + invented, correct + wrong + missed
    precision, recall = ratio(correct, read), ratio(correct, printed)
    both = (precision or 0) + (recall or 0)
    judged = [row for row in rows if row["outcome"] in {"correct", "wrong"}]
    placed = [row["inside"] for row in judged if row.get("inside") is not None and row["outcome"] == "correct"]
    overlaps = [row["iou"] for row in judged if row.get("iou") is not None and row["outcome"] == "correct"]
    supported = [row["supported"] for row in judged if row.get("supported") is not None]
    return {
        "documents": len({row["id"] for row in rows}),
        "printed": printed,
        "read": read,
        "correct": correct,
        "wrong": wrong,
        "missed": missed,
        "invented": invented,
        "correctly_empty": count["correctly_empty"],
        "precision": precision,
        "precision_95": wilson(correct, read),
        "recall": recall,
        "recall_95": wilson(correct, printed),
        "f1": round(2 * precision * recall / both, 4) if precision and recall else (0.0 if printed or read else None),
        "exact_recall": ratio(sum(bool(row.get("exact")) for row in judged), printed),
        "close_recall": ratio(sum(bool(row.get("close")) for row in judged), printed),
        "evidence_supports_value": ratio(sum(supported), len(supported)),
        "evidence_right_page": ratio(
            sum(row["page_ok"] for row in judged if row.get("page_ok") is not None),
            sum(row.get("page_ok") is not None for row in judged),
        ),
        "evidence_placed": ratio(sum(value >= 0.5 for value in placed), len(placed)),
        "evidence_placed_of": len(placed),
        "evidence_mean_iou": round(statistics.mean(overlaps), 3) if overlaps else None,
    }


def grouped(rows: list[dict], *keys: str) -> dict:
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(" | ".join(str(row[key]) for key in keys), []).append(row)
    return {name: summarise(group) for name, group in sorted(groups.items())}


# ---------------------------------------------------------- classification


def classification(truths: list[Truth], predictions: dict[str, dict]) -> dict:
    pairs = [
        (truth.document_type, predictions[truth.id].get("document_type") or "not read")
        for truth in truths
        if truth.document_type and truth.id in predictions
    ]
    if not pairs:
        return {}
    matrix = {kind: collections.Counter(p for t, p in pairs if t == kind) for kind in TYPES}
    per_class = {}
    for kind in TYPES:
        right = matrix[kind][kind]
        printed, claimed = sum(matrix[kind].values()), sum(p == kind for _, p in pairs)
        if not printed:
            continue
        precision, recall = ratio(right, claimed), ratio(right, printed)
        both = (precision or 0) + (recall or 0)
        per_class[kind] = {
            "documents": printed,
            "precision": precision,
            "recall": recall,
            "f1": round(2 * precision * recall / both, 4) if precision and recall else 0.0,
        }
    right = sum(t == p for t, p in pairs)
    return {
        "documents": len(pairs),
        "accuracy": ratio(right, len(pairs)),
        "accuracy_95": wilson(right, len(pairs)),
        "macro_f1": round(statistics.mean(item["f1"] for item in per_class.values()), 4),
        "classes_present": len(per_class),
        "per_class": per_class,
        "confusion": {kind: dict(row) for kind, row in matrix.items() if row},
    }


# --------------------------------------------------------------------- OCR


def _best_order(truth: str, read: str) -> tuple[int, int, int, int]:
    """Labels of Arabic lines list the words in either direction, so the closer one is used."""
    options = [truth]
    if any("\u0600" <= ch <= "\u06ff" for ch in truth):
        options.append(" ".join(reversed(truth.split())))
    best = min(options, key=lambda text: edit_distance(text, read))
    return edit_distance(best, read), len(best), edit_distance(best.split(), read.split()), len(best.split())


def ocr_quality(truths: list[Truth], predictions: dict[str, dict]) -> dict:
    totals = collections.Counter()
    missing = lines = 0
    for truth in truths:
        # A picture that could not be read at all counts as lines with no text, not as nothing.
        unread = [{"text": line.text, "read": ""} for line in truth.lines]
        for line in predictions.get(truth.id, {}).get("lines") or unread:
            lines += 1
            missing += not line["read"].strip()
            for label, fold in (("", False), ("folded_", True)):
                expected, read = ocr_text(line["text"], fold_arabic=fold), ocr_text(line["read"], fold_arabic=fold)
                ce, cn, we, wn = _best_order(expected, read)
                totals.update({f"{label}ce": ce, f"{label}cn": cn, f"{label}we": we, f"{label}wn": wn})
            wanted = collections.Counter(name_key(line["text"]).split())
            got = collections.Counter(name_key(line["read"]).split())
            totals.update(
                {"hit": sum((wanted & got).values()), "wanted": sum(wanted.values()), "got": sum(got.values())}
            )
    if not lines:
        return {}
    return {
        "documents": sum(bool(truth.lines) for truth in truths),
        "lines": lines,
        "characters": totals["cn"],
        "cer": ratio(totals["ce"], totals["cn"]),
        "wer": ratio(totals["we"], totals["wn"]),
        "cer_folded": ratio(totals["folded_ce"], totals["folded_cn"]),
        "word_recall": ratio(totals["hit"], totals["wanted"]),
        "word_precision": ratio(totals["hit"], totals["got"]),
        "lines_not_found": ratio(missing, lines),
    }


# -------------------------------------------------------------- confidence

BANDS = [("low (below 65%)", 0.0, 0.65), ("medium (65 to 84%)", 0.65, 0.85), ("high (85% and above)", 0.85, 1.01)]


def confidence(rows: list[dict], predictions: list[dict]) -> dict:
    """Do higher scores go with fewer mistakes? This describes the scores. It does not calibrate them."""
    scored = [
        row for row in rows if row["confidence"] is not None and row["outcome"] in {"correct", "wrong", "invented"}
    ]
    bands = {}
    for name, low, high in BANDS:
        inside = [row for row in scored if low <= row["confidence"] < high]
        right = sum(row["outcome"] == "correct" for row in inside)
        bands[name] = {
            "values": len(inside),
            "correct": right,
            "share_correct": ratio(right, len(inside)),
            "share_correct_95": wilson(right, len(inside)),
            "mean_score": round(statistics.mean(row["confidence"] for row in inside), 3) if inside else None,
        }
    checked = off = 0
    for prediction in predictions:
        for item in prediction.get("fields", {}).values():
            checked += 1
            total = min(0.98, max(0.05, sum(factor["effect"] for factor in item["factors"] or [])))
            off += abs(total - item["confidence"]) > 0.006
    good = [row["confidence"] for row in scored if row["outcome"] == "correct"]
    bad = [row["confidence"] for row in scored if row["outcome"] != "correct"]
    pairs = len(good) * len(bad)
    ordered = sum((g > b) + 0.5 * (g == b) for g in good for b in bad)
    error = sum(abs(b["share_correct"] - b["mean_score"]) * b["values"] for b in bands.values() if b["values"])
    return {
        "values": len(scored),
        "bands": bands,
        "ranking_auc": round(ordered / pairs, 4) if pairs else None,
        "band_error": round(error / len(scored), 4) if scored else None,
        "scores_checked": checked,
        "scores_that_do_not_match_their_reasons": off,
    }


# --------------------------------------------------------------------- time


def spread(values: list[float]) -> dict:
    ordered = sorted(values)
    return {
        "documents": len(ordered),
        "median": round(statistics.median(ordered), 3),
        "mean": round(statistics.mean(ordered), 3),
        "p90": round(ordered[min(len(ordered) - 1, math.ceil(0.9 * len(ordered)) - 1)], 3),
        "longest": round(ordered[-1], 3),
    }
