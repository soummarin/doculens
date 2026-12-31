"""Runs DocuLens's own processing pipeline on one file, without its database.

``Pipeline`` is the class the worker uses. Only the two steps that write to the database and
the page-image cache are replaced, so what is measured is what the product does.
"""

import hashlib
import inspect
import math
import pickle
import resource
import sys
import time
from pathlib import Path

from evaluation.paths import CACHE, DATA
from evaluation.truth import Truth

MIME = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".png": "image/png", ".tiff": "image/tiff"}


class _Storage:
    def clear_derived(self, _document_id: str) -> None:
        """Nothing is stored during a measurement."""


class Bench:
    def __init__(self, *, model: str | None = None, use_cache: bool = True, max_pages: int = 300) -> None:
        from app.services import pipeline
        from app.services.local_llm.client import OllamaClient
        from app.services.ocr import engine as ocr
        from app.services.ocr import photo
        from app.services.pdf_extraction import reader
        from app.services.preferences import Preferences

        outer = self

        class Measured(pipeline.Pipeline):
            def __init__(self) -> None:
                self.storage = _Storage()
                self.local_model = OllamaClient("http://127.0.0.1:11434", 180)

            def _progress(self, *_args, **_kwargs) -> None:
                pass

            def _keep_page_image(self, *_args) -> None:
                pass

            def _save(self, _job, _worker, content, classification, fields, engine, *_rest) -> None:
                outer.saved = (content, classification, fields, engine)

        self.pipeline = Measured()
        self.preferences = Preferences(local_model_enabled=bool(model), local_model=model, max_pages=max_pages)
        self.use_cache = use_cache
        self.saved = None
        # OCR is slow and does not change while the extraction rules are being worked on.
        source = inspect.getsource(ocr) + inspect.getsource(reader) + inspect.getsource(pipeline.Pipeline._read)
        if photo.check_photo_reader().available:
            source += inspect.getsource(photo)
        self.cache = CACHE / hashlib.sha256(source.encode()).hexdigest()[:12]
        self.turns: list[tuple[int, float]] = []
        self._watch_turns(ocr)

    def _watch_turns(self, ocr) -> None:
        """Note how pages were turned, so labelled boxes can be turned the same way."""
        read = ocr.OcrEngine.read

        def watched(engine, image, page_number):
            result = read(engine, image, page_number)
            while len(self.turns) < page_number:
                self.turns.append((0, 0.0))
            self.turns[page_number - 1] = (result.turned, result.tilt)
            return result

        ocr.OcrEngine.read = watched

    def _read(self, truth: Truth):
        from app.services.classification.language import detect_language
        from app.services.layout import DocumentContent, build_lines
        from app.services.ocr.engine import OcrEngine

        cached = self.cache / f"{truth.id}.pkl"
        if self.use_cache and cached.exists():
            stored = pickle.loads(cached.read_bytes())
            pages = stored["pages"]
            for page in pages:
                words = [word for line in page.lines for word in line.words]
                page.lines = build_lines(words, page.number, ocr=page.method == "ocr")
            content = DocumentContent(pages, warnings=stored["warnings"])
            content.language = detect_language(content.text)
            return content, OcrEngine(self.preferences.ocr_languages), stored["turns"], stored["seconds"]
        self.turns.clear()
        path = DATA / truth.file
        started = time.perf_counter()
        content, engine = self.pipeline._read(0, "", truth.id, path, MIME[path.suffix], None, self.preferences)
        seconds = time.perf_counter() - started
        turns = list(self.turns)
        if self.use_cache:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(
                pickle.dumps({"pages": content.pages, "warnings": content.warnings, "turns": turns, "seconds": seconds})
            )
        return content, engine, turns, seconds

    def run(self, truth: Truth) -> dict:
        from app.core.errors import ProcessingError
        from app.services.validation.rules import validate

        record = {"id": truth.id, "source": truth.source, "split": truth.split}
        try:
            content, engine, turns, read_seconds = self._read(truth)
        except ProcessingError as exc:
            return record | {"error": exc.code}
        started = time.perf_counter()
        self.pipeline._extract_and_save(0, "", content, engine, None, None, self.preferences, started)
        seconds = time.perf_counter() - started
        content, kind, fields, used = self.saved
        found = {item.name: item for item in fields}
        lines = []
        if truth.lines:
            words = [word for page in content.pages for line in page.lines for word in line.words]
            lines = [{"text": item.text, "read": _text_inside(item.box, words, content, turns)} for item in truth.lines]
        return record | {
            "document_type": str(kind.type),
            "type_confidence": kind.confidence,
            "type_method": kind.method,
            "language": content.language,
            "engine": used,
            "fields": {
                name: {
                    "value": item.value,
                    "confidence": item.confidence,
                    "factors": item.factors,
                    "method": item.method,
                    "page": item.page,
                    "evidence": item.evidence,
                    "boxes": item.boxes,
                }
                for name, item in found.items()
                if item.value is not None
            },
            "true_boxes": {
                name: turn_boxes(value.boxes, turns, content) for name, value in truth.fields.items() if value.boxes
            },
            "lines": lines,
            "issues": [
                issue.code if hasattr(issue, "code") else issue["code"]
                for issue in validate(kind.type, {k: v.value for k, v in found.items()})
            ],
            "warnings": [warning["code"] for warning in content.warnings],
            "pages": [
                {"method": page.method, "words": page.word_count, "ocr_confidence": page.ocr_confidence}
                for page in content.pages
            ],
            "turns": turns,
            "seconds": {"read": round(read_seconds, 3), "extract": round(seconds, 3)},
            "peak_mb": peak_memory(),
        }


def peak_memory() -> int:
    """Largest memory use of this process so far, in megabytes. macOS counts bytes, Linux kilobytes."""
    used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(used / 1e6 if sys.platform == "darwin" else used / 1e3)


def _turn_point(x: float, y: float, clockwise: int, angle: float, ratio: float) -> tuple[float, float]:
    """Follow a point (as fractions of the page) through the two rotations OCR applies."""
    width, height = ratio, 1.0
    x, y = x * width, y * height
    for _ in range((clockwise // 90) % 4):
        x, y, width, height = height - y, x, height, width
    if angle:
        theta = math.radians(angle)
        dx, dy = x - width / 2, y - height / 2
        x = dx * math.cos(theta) + dy * math.sin(theta) + width / 2
        y = -dx * math.sin(theta) + dy * math.cos(theta) + height / 2
    return x / width, y / height


def turn_boxes(boxes: list[dict], turns: list[tuple[int, float]], content) -> list[dict]:
    if not turns or not any(any(turn) for turn in turns):
        return boxes
    turned = []
    for box in boxes:
        clockwise, angle = turns[box["page"] - 1] if box["page"] <= len(turns) else (0, 0.0)
        page = content.page(box["page"])
        # The page as DocuLens sees it is already upright. The label was drawn before that.
        ratio = page.height / page.width if (clockwise // 90) % 2 else page.width / page.height
        corners = [
            _turn_point(x, y, clockwise, angle, ratio)
            for x in (box["x"], box["x"] + box["w"])
            for y in (box["y"], box["y"] + box["h"])
        ]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        turned.append({"page": box["page"], "x": min(xs), "y": min(ys), "w": max(xs) - min(xs), "h": max(ys) - min(ys)})
    return turned


def _text_inside(box: dict, words, content, turns) -> str:
    """What OCR read inside a labelled line."""
    from app.services.layout import build_lines

    box = turn_boxes([box], turns, content)[0]
    page = content.page(box["page"])
    slack = 0.25 * box["h"]
    inside = [
        word
        for word in words
        if word.page == box["page"]
        and box["x"] - 0.01 <= (word.x0 + word.x1) / 2 / page.width <= box["x"] + box["w"] + 0.01
        and box["y"] - slack <= word.y_center / page.height <= box["y"] + box["h"] + slack
    ]
    return " ".join(line.text for line in build_lines(inside, box["page"], ocr=True))


def clear_cache(folder: Path = CACHE) -> None:
    for path in folder.glob("*/*.pkl"):
        path.unlink()
