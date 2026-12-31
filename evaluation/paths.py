"""Where the benchmark keeps things. Everything downloaded stays out of Git."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
DATA = ROOT / "data"  # downloaded documents and their converted labels
CACHE = ROOT / "cache"  # recognised words, so extraction can be measured again without repeating OCR
RUNS = ROOT / "runs"  # every prediction of every run
MANIFESTS = ROOT / "manifests"
EXAMPLES = ROOT / "examples"
RESULTS = ROOT / "results"
