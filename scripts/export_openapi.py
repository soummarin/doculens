"""Write the API schema that the frontend types are generated from.

    backend/.venv/bin/python scripts/export_openapi.py
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["DOCULENS_DATA_DIR"] = tempfile.mkdtemp()

from app.main import create_app  # noqa: E402

target = ROOT / "frontend" / "src" / "types" / "openapi.json"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n")
print(target.relative_to(ROOT))
