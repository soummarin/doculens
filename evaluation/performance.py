"""Time and memory, measured on this computer one document at a time and without any cache."""

import json
import os
import statistics
import subprocess
import sys
import time

from evaluation import paths, truth

_CHILD = """
import json, resource, sys, time
start = time.perf_counter()
from evaluation.engine import Bench
from evaluation import truth, paths
bench = Bench(use_cache=False)
loaded = time.perf_counter() - start
record = next(r for r in truth.load(paths.DATA / sys.argv[1] / "truth.jsonl") if r.id == sys.argv[2])
runs = []
for _ in range(int(sys.argv[3])):
    begin = time.perf_counter()
    result = bench.run(record)
    runs.append([time.perf_counter() - begin, result["seconds"]["read"], result["seconds"]["extract"]])
used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
children = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
unit = 1e6 if sys.platform == "darwin" else 1e3
print(json.dumps({"load": loaded, "runs": runs, "pages": len(result["pages"]), "memory_mb": round(used / unit), "tesseract_mb": round(children / unit)}))
"""


def _page_count(record: truth.Truth) -> int:
    import pymupdf

    with pymupdf.open(paths.DATA / record.file) as document:
        return document.page_count


def measure(ocr: str, repeats: int = 5) -> dict:
    """A new process for each kind of document, so the first run shows the cold start."""
    pick = [("samples", "invoice-halden-pryce", "Digital PDF, 1 page"),
            ("samples", "claim-form-scan", "Scanned PDF, 1 page"),
            ("samples", "receipt-cafe-marlowe", "Photo of a receipt"),
            ("samples", "invoice-al-waha", "Arabic scan, 1 page")]  # fmt: skip
    contracts = paths.DATA / "cuad" / "truth.jsonl"
    if contracts.exists():
        development = [record for record in truth.load(contracts) if record.split == "dev"]
        length, name = max((_page_count(record), record.id) for record in development)
        pick.append(("cuad", name, f"Digital contract, {length} pages"))
    environment = os.environ | {
        "DOCULENS_PHOTO_OCR": "auto" if ocr == "photos" else "off",
        "PYTHONPATH": os.pathsep.join(sys.path),
    }
    results = {}
    for source, name, label in pick:
        started = time.perf_counter()
        done = subprocess.run(
            [sys.executable, "-c", _CHILD, source, name, str(repeats)],
            capture_output=True, text=True, check=True, env=environment, cwd=paths.PROJECT,
        )  # fmt: skip
        found = json.loads(done.stdout.strip().splitlines()[-1])
        whole = [run[0] for run in found["runs"]]
        later = whole[1:] or whole
        results[label] = {
            "pages": found["pages"],
            "program_start_s": round(found["load"], 3),
            "first_run_s": round(whole[0], 3),
            "later_runs": len(later),
            "later_median_s": round(statistics.median(later), 3),
            "later_longest_s": round(max(later), 3),
            "read_median_s": round(statistics.median(run[1] for run in found["runs"][1:] or found["runs"]), 3),
            "extract_median_s": round(statistics.median(run[2] for run in found["runs"][1:] or found["runs"]), 3),
            "per_page_s": round(statistics.median(later) / found["pages"], 3),
            "memory_mb": found["memory_mb"],
            "tesseract_mb": found["tesseract_mb"],
            "measured_in_s": round(time.perf_counter() - started, 1),
        }
    return results
