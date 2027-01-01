"""python -m evaluation <fetch | run | classify | split | robustness | performance | model | publish | report>"""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

from evaluation import paths, truth
from evaluation.remote import sha256
from evaluation.sources import SOURCES

SUFFIX = {b"%PDF": ".pdf", b"\x89PNG": ".png", b"\xff\xd8\xff\xe0": ".jpg", b"II*\x00": ".tiff"}


def _suffix(data: bytes) -> str:
    return next((name for start, name in SUFFIX.items() if data.startswith(start)), ".jpg")


def _manifest(name: str):
    return paths.MANIFESTS / f"{name}.json"


def _chosen(args) -> list[str]:
    skipped = set(args.skip or [])
    return [name for name in args.sources or SOURCES if name not in skipped]


# ------------------------------------------------------------------- fetch


def _fetch_one(name: str) -> str:
    source = SOURCES[name]
    path = _manifest(name)
    known = path.exists()
    entries = json.loads(path.read_text())["files"] if known else source.select()
    if name == "samples":
        entries = source.select()
    folder = paths.DATA / name
    folder.mkdir(parents=True, exist_ok=True)
    records, changed, size = [], [], 0
    for entry, data, labels in source.download(entries):
        digest = sha256(data)
        if entry.get("sha256") and entry["sha256"] != digest:
            changed.append(entry["id"])
        entry.update(sha256=digest, bytes=len(data), file=f"{name}/{entry['id']}{_suffix(data)}")
        (paths.DATA / entry["file"]).write_bytes(data)
        size += len(data)
        record = source.convert(entry, labels)
        if record:
            records.append(record)
    records.sort(key=lambda item: item.id)
    truth.save(folder / "truth.jsonl", records)
    if not known or name == "samples":
        paths.MANIFESTS.mkdir(exist_ok=True)
        about = {
            "name": source.name,
            "title": source.title,
            "category": source.category,
            "licence": source.licence,
            "licence_url": source.licence_url,
            "home": source.home,
            "citation": source.citation,
            "selected_on": date.today().isoformat(),
            "files": sorted(entries, key=lambda item: item["id"]),
        }
        path.write_text(json.dumps(about, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    note = f", {len(changed)} differ from the recorded checksum: {', '.join(changed[:5])}" if changed else ""
    return f"{name}: {len(records)} documents, {size / 1e6:.1f} MB{note}"


def fetch(args) -> int:
    failed = 0
    with ProcessPoolExecutor(4) as pool:
        jobs = {name: pool.submit(_fetch_one, name) for name in _chosen(args)}
        for name, job in jobs.items():
            try:
                print(job.result(), flush=True)
            except Exception as exc:  # One unreachable server must not stop the others.
                failed += 1
                print(f"{name}: could not be downloaded ({type(exc).__name__}: {exc})", flush=True)
    return 1 if failed else 0


# --------------------------------------------------------------------- run

_BENCH = None


def _start(model: str | None, use_cache: bool, ocr: str) -> None:
    global _BENCH
    os.environ["DOCULENS_PHOTO_OCR"] = "auto" if ocr == "photos" else "off"
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    from evaluation.engine import Bench

    _BENCH = Bench(model=model, use_cache=use_cache)


def _one(record: truth.Truth) -> dict:
    try:
        return _BENCH.run(record)
    except Exception as exc:
        return {
            "id": record.id,
            "source": record.source,
            "split": record.split,
            "error": f"crash: {type(exc).__name__}: {exc}",
        }


def load_truths(names: list[str], split: str) -> list[truth.Truth]:
    records = []
    for name in names:
        path = paths.DATA / name / "truth.jsonl"
        if not path.exists():
            print(f"{name}: not downloaded, so it is left out. Run: ./doculens benchmark fetch", file=sys.stderr)
            continue
        records += [record for record in truth.load(path) if split in {"all", record.split}]
    return records


def _first_of_each(records: list[truth.Truth], count: int | None, skip: int = 0) -> list[truth.Truth]:
    seen: dict[str, int] = {}
    kept = []
    for record in records:
        seen[record.source] = seen.get(record.source, 0) + 1
        if seen[record.source] > skip and (count is None or seen[record.source] <= skip + count):
            kept.append(record)
    return kept


def model(args) -> int:
    from evaluation.local_model import compare

    names = args.sources or ["cuad", "cord", "coru", "fatura", "digital"]
    records = _first_of_each(load_truths(names, args.split), args.per_source, args.skip)
    chosen = {"split": args.split, "per_source": args.per_source, "skipped": args.skip}
    return compare(args.model, records, _environment(args) | chosen, args.ocr)


def run(args) -> int:
    from evaluation.report import write_run

    records = _first_of_each(load_truths(_chosen(args), args.split), args.per_source)
    if not records:
        print("Nothing to measure.", file=sys.stderr)
        return 1
    started = time.perf_counter()
    if args.workers == 1:
        _start(args.model, not args.no_cache, args.ocr)
        predictions = [_one(record) for record in records]
    else:
        with ProcessPoolExecutor(
            args.workers, initializer=_start, initargs=(args.model, not args.no_cache, args.ocr)
        ) as pool:
            predictions = list(pool.map(_one, records))
    folder = paths.RUNS / args.name
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "predictions.jsonl").open("w", encoding="utf-8") as out:
        for prediction in predictions:
            out.write(json.dumps(prediction, ensure_ascii=False, default=str) + "\n")
    environment = _environment(args) | {
        "workers": args.workers,
        "engine": f"rules + {args.model}" if args.model else "rules",
        "split": args.split,
    }
    write_run(folder, records, predictions, environment, show_errors=args.errors)
    print(
        f"{len(records)} documents in {time.perf_counter() - started:.0f} s. Details: {folder.relative_to(paths.PROJECT)}"
    )
    return 0


def _read_for_types(record: truth.Truth):
    """Read one document like the application does, and note what its rules say about the type."""
    from app.core.errors import ProcessingError
    from app.services.classification.rules import classify as by_rules
    from evaluation.classify import Reading

    try:
        content = _BENCH._read(record)[0]
    except ProcessingError:
        return Reading(record, None, "not read", False, 0.0)
    started = time.perf_counter()
    said = by_rules(content)
    return Reading(record, content.text, str(said.type), said.uncertain, time.perf_counter() - started)


def classify(args) -> int:
    from evaluation import classify as types

    try:
        import sklearn
    except ImportError:
        print(
            "This comparison needs scikit-learn, which DocuLens itself does not use. Install it with:\n"
            "  backend/.venv/bin/pip install -r evaluation/requirements-classify.txt",
            file=sys.stderr,
        )
        return 1
    # Training always uses the development documents, so they are read for both splits.
    wanted = {"dev", args.split}
    records = [item for item in load_truths([*types.SOURCES, types.FORMS], "all") if item.split in wanted]
    if {item.source for item in records} != {*types.SOURCES, types.FORMS}:
        return 1
    with ProcessPoolExecutor(args.workers, initializer=_start, initargs=(None, True, args.ocr)) as pool:
        readings = list(pool.map(_read_for_types, records))
    forms = [item for item in readings if item.truth.source == types.FORMS and item.truth.split == args.split]
    readings = [item for item in readings if item.truth.source != types.FORMS]
    found = types.compare(readings, args.split)
    everything = types.train([item for item in readings if item.truth.split == "dev"])
    found |= {
        "strongest_words": types.strongest_words(everything, readings),
        "forms_of_no_known_type": types.unknown_kinds(everything, forms),
    }
    environment = _environment(args) | {"split": args.split, "scikit-learn": sklearn.__version__, "seed": types.SEED}
    target = paths.RUNS / f"classify-{args.split}.json"
    paths.RUNS.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"environment": environment} | found, indent=1, ensure_ascii=False) + "\n")
    for item in found["scenarios"].values():
        print(f"\n{item['title']}\n{'':8}{'right':>12}{'macro F1':>10}{'wrong type':>12}{'to a person':>13}{'ms':>8}")
        for method in types.METHODS:
            row = item[method]
            right = f"{sum(hits for hits, _ in row['right_by_source'].values())}/{row['documents']}"
            print(
                f"{method:8}{right:>12}{row['macro_f1']:10.3f}{row['wrong_type']:12}{row['left_to_a_person']:13}{row['median_ms']:8.2f}"
            )
        print(f"against the rules: {item['against_rules']}")
    print(f"\nForms of no known type: {found['forms_of_no_known_type']}")
    print(f"Clearly better than the rules: {found['clearly_better']}\nDetails: {target.relative_to(paths.PROJECT)}")
    return 0


def _read_pages(record: truth.Truth):
    from app.core.errors import ProcessingError

    try:
        return record, _BENCH._read(record)[0].pages
    except ProcessingError:
        return record, None


def split(args) -> int:
    from evaluation import split as splits
    from evaluation.classify import SOURCES as joined

    records = load_truths(joined, "dev")
    if {item.source for item in records} != set(joined):
        return 1
    with ProcessPoolExecutor(args.workers, initializer=_start, initargs=(None, True, args.ocr)) as pool:
        documents = [(record, pages) for record, pages in pool.map(_read_pages, records) if pages]
    found = splits.compare(documents)
    environment = _environment(args) | {"split": "dev", "seed": splits.SEED, "longest_document": splits.LONGEST}
    target = paths.RUNS / "split-dev.json"
    paths.RUNS.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"environment": environment} | found, indent=1) + "\n")
    for name, half in found.items():
        print(f"\n{name}: composed files\n{'':24}{'precision':>10}{'recall':>8}{'F1':>7}{'perfect':>12}")
        for method, row in half["groups"]["all"].items():
            shown = [f"{row[key]:.3f}" if row[key] is not None else "-" for key in ("precision", "recall", "f1")]
            print(f"{method:24}{shown[0]:>10}{shown[1]:>8}{shown[2]:>7}{row['perfect']:>8}/{row['files']}")
        print(f"missed starts: {half['missed_by_type']}\nreal files of several pages: {half['real_files']}")
    print(f"\nDetails: {target.relative_to(paths.PROJECT)}")
    return 0


def _environment(args) -> dict:
    return {
        "date": date.today().isoformat(),
        "computer": _computer(),
        "system": f"{platform.system()} {platform.mac_ver()[0] or platform.release()} {platform.machine()}",
        "python": platform.python_version(),
        "tesseract": _tesseract(),
        "ocr": args.ocr,
        "code": _code_version(),
    }


READING = {
    "classification",
    "extraction",
    "layout.py",
    "local_llm",
    "ocr",
    "pdf_extraction",
    "pipeline.py",
    "validation",
}


def _code_version() -> str:
    """Fingerprint of the code that reads documents, so that a result can be tied to the version it came from."""
    import app.services

    services = Path(next(iter(app.services.__path__)))
    digest = hashlib.sha256()
    for path in sorted(services.rglob("*.py")):
        # The rest, such as exports and the figures of the overview, cannot change what is read.
        if path.relative_to(services).parts[0] in READING:
            digest.update(path.relative_to(services).as_posix().encode() + path.read_bytes())
    return digest.hexdigest()[:12]


def publish(args) -> int:
    """Copy the figures of a finished run into evaluation/results, which is part of the repository."""
    from evaluation.report import figures, write_figures

    folder = paths.RUNS / args.run
    paths.RESULTS.mkdir(exist_ok=True)
    if folder.with_suffix(".json").is_file():  # Robustness and performance have no labelled values to leave out.
        (paths.RESULTS / f"{args.name}.json").write_text(
            folder.with_suffix(".json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        print(f"Written: evaluation/results/{args.name}.json")
        return 0
    predictions = [json.loads(line) for line in (folder / "predictions.jsonl").read_text(encoding="utf-8").splitlines()]
    wanted = {item["id"] for item in predictions}
    records = [record for record in load_truths(list(SOURCES), "all") if record.id in wanted]
    environment = json.loads((folder / "results.json").read_text(encoding="utf-8"))["environment"]
    # Figures are always computed again, so that runs from different days are scored by the same rules.
    result, rows = figures(records, predictions)
    write_figures(paths.RESULTS / args.name, environment, result, rows, public_only=True)
    print(f"Written: evaluation/results/{args.name}.json and .csv ({len(records)} documents)")
    return 0


def report(_args) -> int:
    from evaluation.document import build

    target = paths.PROJECT / "docs" / "BENCHMARK_REPORT.md"
    target.write_text(build(), encoding="utf-8")
    print(f"Written: {target.relative_to(paths.PROJECT)}")
    return 0


def robustness(args) -> int:
    from evaluation import robustness as damage

    os.environ["DOCULENS_PHOTO_OCR"] = "auto" if args.ocr == "photos" else "off"
    if not (paths.DATA / "samples" / "truth.jsonl").exists():
        _fetch_one("samples")
    jobs = damage.build()
    with ProcessPoolExecutor(args.workers, initializer=_start, initargs=(None, False, args.ocr)) as pool:
        predictions = list(pool.map(_one, [record for _, record in jobs]))
    found = damage.table(jobs, predictions)
    paths.RUNS.mkdir(parents=True, exist_ok=True)
    target = paths.RUNS / f"robustness-{args.ocr}.json"
    target.write_text(
        json.dumps({"environment": _environment(args), "conditions": found}, indent=1, ensure_ascii=False) + "\n"
    )
    print(f"{'condition':28}{'right':>8}{'wrong':>8}")
    for name, item in found.items():
        print(f"{name:28}{100 * item['share_right']:7.1f}%{100 * item['share_wrong']:7.1f}%")
    return 0


def performance(args) -> int:
    from evaluation.performance import measure

    found = measure(args.ocr)
    paths.RUNS.mkdir(parents=True, exist_ok=True)
    target = paths.RUNS / f"performance-{args.ocr}.json"
    target.write_text(
        json.dumps({"environment": _environment(args), "documents": found}, indent=1, ensure_ascii=False) + "\n"
    )
    print(f"{'document':32}{'first':>8}{'median':>8}{'per page':>10}{'memory':>9}")
    for name, item in found.items():
        print(
            f"{name:32}{item['first_run_s']:7.2f}s{item['later_median_s']:7.2f}s{item['per_page_s']:9.3f}s{item['memory_mb']:6} MB"
        )
    return 0


def _computer() -> str:
    if sys.platform != "darwin":
        return platform.processor() or platform.machine()
    ask = lambda key: subprocess.run(["sysctl", "-n", key], capture_output=True, text=True, check=False).stdout.strip()  # noqa: E731
    return f"{ask('machdep.cpu.brand_string')}, {ask('hw.ncpu')} cores, {int(ask('hw.memsize') or 0) // 2**30} GB"


def _tesseract() -> str | None:
    from app.services.ocr.engine import check_ocr

    return check_ocr().version


def main() -> int:
    parser = argparse.ArgumentParser(prog="./doculens benchmark", description="Measure DocuLens on labelled documents.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, action, text in (
        ("fetch", fetch, "Download the documents listed in the manifests and check them"),
        ("run", run, "Process them and write the figures"),
        ("classify", classify, "Compare the rules with a trained model for choosing the type of a document"),
        ("split", split, "Join development documents and see whether the places where they begin are found"),
        ("robustness", robustness, "Damage known documents step by step and see what is still read"),
        ("performance", performance, "Measure time and memory on this computer"),
        ("model", model, "Compare the rules alone with the rules and a local Ollama model"),
        ("publish", publish, "Score a finished run again and store its figures in evaluation/results"),
        ("report", report, "Write docs/BENCHMARK_REPORT.md from evaluation/results"),
    ):
        sub = commands.add_parser(name, help=text, description=text)
        sub.set_defaults(action=action)
        if name == "publish":
            sub.add_argument("run", help="folder under evaluation/runs")
            sub.add_argument("name", help="name under evaluation/results")
        if name == "model":
            sub.add_argument("model", help="a model that Ollama already has, such as gemma3:1b")
            sub.add_argument(
                "--sources",
                nargs="+",
                choices=list(SOURCES),
                help="which documents (default: the public ones with labelled fields)",
            )
            sub.add_argument("--per-source", type=int, default=10, metavar="N")
            sub.add_argument("--split", choices=["dev", "test"], default="test")
            sub.add_argument("--skip", type=int, default=0, metavar="N", help="leave out the first N of each source")
        if name == "classify":
            sub.add_argument("--split", choices=["dev", "test"], default="dev", help="which documents to ask about")
        if name in {"run", "robustness", "performance", "model", "classify", "split"}:
            sub.add_argument("--ocr", choices=["tesseract", "photos"], default="tesseract", help="how scans are read")
        if name in {"robustness", "classify", "split"}:
            sub.add_argument("--workers", type=int, default=4)
        if name not in {"run", "fetch"}:
            continue
        sub.add_argument("sources", nargs="*", metavar="source", help=f"one or more of: {', '.join(SOURCES)}")
        sub.add_argument("--skip", action="append", choices=list(SOURCES), help="leave a source out")
        if name == "run":
            sub.add_argument("--split", choices=["dev", "test", "all"], default="test")
            sub.add_argument("--name", default="latest", help="folder under evaluation/runs")
            sub.add_argument("--workers", type=int, default=4)
            sub.add_argument("--per-source", type=int, metavar="N", help="only the first N documents of each source")
            sub.add_argument("--model", help="also use this local Ollama model")
            sub.add_argument("--no-cache", action="store_true", help="repeat OCR even if it was done before")
            sub.add_argument("--errors", action="store_true", help="list mistakes. Only for the dev split")
    args = parser.parse_args()
    unknown = [name for name in getattr(args, "sources", None) or [] if name not in SOURCES]
    if unknown:
        parser.error(f"unknown source: {', '.join(unknown)}. Choose from: {', '.join(SOURCES)}")
    if args.command == "run" and args.errors and args.split != "dev":
        parser.error("--errors is only for --split dev, so that the rules are never adjusted to the test documents")
    return args.action(args)
