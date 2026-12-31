"""The same documents twice: with the rules alone, then with a model that is already installed in Ollama."""

import json
import statistics
import sys
import time
import urllib.error
import urllib.request

from evaluation import paths
from evaluation.report import figures, write_figures

OLLAMA = "http://127.0.0.1:11434"


def _ask(path: str) -> dict:
    # An empty ProxyHandler keeps the request on this computer whatever the environment says.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(OLLAMA + path, timeout=5) as answer:
        return json.load(answer)


def describe(name: str) -> dict:
    installed = {item["name"]: item for item in _ask("/api/tags").get("models", [])}
    if name not in installed:
        raise SystemExit(f"{name} is not installed in Ollama. Installed: {', '.join(installed) or 'nothing'}")
    item = installed[name]
    details = item.get("details") or {}
    return {
        "name": name,
        "digest": str(item.get("digest", ""))[:12],
        "ollama": _ask("/api/version").get("version"),
        "parameters": details.get("parameter_size"),
        "quantization": details.get("quantization_level"),
        "size_mb": round(item.get("size", 0) / 1e6),
    }


def compare(name: str, records: list, environment: dict, ocr: str) -> int:
    from evaluation import cli

    try:
        about = describe(name)
    except (urllib.error.URLError, OSError):
        print("Ollama is not running. Start it with: ollama serve", file=sys.stderr)
        return 1
    cli._start(None, True, ocr)
    found = {}
    for label, model in (("rules", None), ("local", name)):
        preferences = cli._BENCH.preferences
        preferences.local_model_enabled, preferences.local_model = bool(model), model
        started = time.perf_counter()
        found[label] = []
        for number, record in enumerate(records, 1):
            found[label].append(cli._one(record))
            if model:
                print(f"{number} of {len(records)}: {record.id}", flush=True)
        print(f"{label}: {time.perf_counter() - started:.0f} s", flush=True)
    about["memory_mb"] = next(
        (round(m["size"] / 1e6) for m in _ask("/api/ps").get("models", []) if m["name"] == name), None
    )

    for label, predictions in found.items():
        folder = paths.RUNS / f"model-{label}"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "predictions.jsonl").open("w", encoding="utf-8") as out:
            out.writelines(json.dumps(item, ensure_ascii=False, default=str) + "\n" for item in predictions)
    suggestions = summarise(records, found)
    if environment["split"] == "test":  # A look at development documents must not replace the published comparison.
        write(records, found, about, suggestions, environment)
    print(json.dumps({"model": about, "suggestions": suggestions}, indent=1))
    return 0


def summarise(records: list, found: dict[str, list[dict]]) -> dict:
    """What the model added, and whether it was right."""
    _, rows = figures(records, found["local"])
    added = [row for row in rows if row["method"] == "local_model"]
    checked = [row for row in added if row.get("supported") is not None]
    truth = {record.id: record.document_type for record in records}
    pairs = [
        (truth[a["id"]], a.get("document_type"), b.get("document_type"))
        for a, b in zip(found["rules"], found["local"], strict=True)
    ]
    changed = [(right, before, after) for right, before, after in pairs if before != after]
    seconds = {label: [i["seconds"]["extract"] for i in items if "seconds" in i] for label, items in found.items()}

    def warned(code: str) -> int:
        return sum(code in item.get("warnings", []) for item in found["local"])

    return {
        "accepted": sum(
            f["method"] == "local_model" for item in found["local"] for f in item.get("fields", {}).values()
        ),
        "added": len(added),
        "right": sum(row["outcome"] == "correct" for row in added),
        "wrong": sum(row["outcome"] != "correct" for row in added),
        "evidence_checked": len(checked),
        "evidence_holds_value": sum(bool(row["supported"]) for row in checked),
        "documents_with_rejections": warned("model_suggestions_rejected"),
        "failed_documents": warned("local_model_failed"),
        "types_changed": len(changed),
        "types_corrected": sum(after == right for right, _, after in changed),
        "types_spoiled": sum(before == right for right, before, _ in changed),
        "seconds_rules": round(statistics.median(seconds["rules"]), 3),
        "seconds_model": round(statistics.median(seconds["local"]), 1),
        "seconds_model_longest": round(max(seconds["local"]), 1),
    }


def write(records: list, found: dict[str, list[dict]], about: dict, suggestions: dict, environment: dict) -> None:
    paths.RESULTS.mkdir(exist_ok=True)
    for label, predictions in found.items():
        result, rows = figures(records, predictions)
        engine = "rules"
        if label == "local":
            engine += f" + {about['name']}"
            result |= {"model": about, "suggestions": suggestions}
        write_figures(
            paths.RESULTS / f"model-{label}", environment | {"engine": engine}, result, rows, public_only=True
        )
