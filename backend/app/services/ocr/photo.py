"""Optional reader for photographs, using PaddleOCR's models through RapidOCR.

Tesseract expects flat, evenly lit pages and loses whole lines on phone photos of
receipts. These models find text line by line and cope far better (the figures are in
docs/BENCHMARK_REPORT.md). They run on the processor of this computer.

The packages and model files are installed by ``./doculens ocr-setup --photos``. Every
model is given to the library as a local file and checked first, because the library
would otherwise download what it does not find.
"""

import hashlib
import importlib.util
import logging
import math
import re
import statistics
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from app.core.config import PROJECT_ROOT, get_settings
from app.services.layout import Word, normalize_token

logger = logging.getLogger("doculens.ocr")

SETUP_HINT = "Run ./doculens ocr-setup --photos."
# File name and SHA-256 of each model. The first two come inside the rapidocr package.
MODELS = {
    "detect": ("PP-OCRv6_det_small.onnx", "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f"),
    "latin": ("PP-OCRv6_rec_small.onnx", "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884"),
    "arabic": ("arabic_PP-OCRv5_rec_mobile.onnx", "c1192e632d0baa9146ae5b756a0e635e3dc63c1733737ebfd1629e87144e9295"),
}
_LONGEST_SIDE = 2600
_LEAST_CERTAIN = 0.4
_ARABIC = ("\u0600", "\u06ff")


@dataclass(frozen=True)
class PhotoReaderStatus:
    available: bool
    version: str | None = None
    arabic: bool = False
    message: str | None = None


@dataclass
class Row:
    """One line of text as found on the picture. Corners run clockwise from the start of the text."""

    text: str
    score: float
    corners: np.ndarray
    parts: list[tuple[str, np.ndarray]]


def _folders() -> list[Path]:
    folders = [PROJECT_ROOT / ".tools" / "photo-ocr"]
    spec = importlib.util.find_spec("rapidocr")
    if spec and spec.submodule_search_locations:
        folders.append(Path(next(iter(spec.submodule_search_locations))) / "models")
    return folders


@lru_cache
def _checked(name: str) -> Path | None:
    """The model file, if it is present and is the expected one."""
    filename, expected = MODELS[name]
    for folder in _folders():
        path = folder / filename
        if not path.is_file():
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            logger.warning("photo_model_checksum", extra={"model": filename})
            continue
        return path
    return None


@lru_cache
def check_photo_reader() -> PhotoReaderStatus:
    if get_settings().photo_ocr == "off":
        return PhotoReaderStatus(False, message="The photo reader is switched off (DOCULENS_PHOTO_OCR=off).")
    if not all(importlib.util.find_spec(name) for name in ("rapidocr", "onnxruntime", "cv2")):
        return PhotoReaderStatus(False, message=f"Not installed. {SETUP_HINT}")
    if not (_checked("detect") and _checked("latin")):
        return PhotoReaderStatus(False, message=f"Its model files are missing. {SETUP_HINT}")
    from importlib.metadata import version

    return PhotoReaderStatus(True, version("rapidocr"), arabic=_checked("arabic") is not None)


@lru_cache
def _engine(script: str):
    from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

    settings: dict = {
        "Global.log_level": "critical",
        "Global.max_side_len": _LONGEST_SIDE,
        "Global.text_score": 0.0,  # Unsure lines may be Arabic, so they are only dropped after that check.
        "Global.use_cls": False,
        "EngineConfig.onnxruntime.intra_op_num_threads": 4,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        "Det.model_path": str(_checked("detect")),
        "Det.limit_type": "max",
        "Det.limit_side_len": get_settings().photo_ocr_side,
        "Rec.model_path": str(_checked(script)),
    }
    if script == "arabic":
        settings |= {
            "Rec.lang_type": LangRec.ARABIC,
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_type": ModelType.MOBILE,
        }
    return RapidOCR(params=settings)


def _pixels(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGB"))[:, :, ::-1].copy()  # The models expect blue first.


def find_rows(image: Image.Image) -> list[Row]:
    # Every switch is passed each time: the library keeps the value of the call before.
    result = _engine("latin")(_pixels(image), use_det=True, use_cls=False, use_rec=True, return_word_box=True)
    texts, scores, boxes = (
        getattr(result, "txts", None),
        getattr(result, "scores", None),
        getattr(result, "boxes", None),
    )
    if not texts or boxes is None:
        return []
    details = result.word_results if len(result.word_results) == len(texts) else [()] * len(texts)
    return [
        Row(_join_spaced_digits(text), float(score), np.asarray(corners, dtype=float), _parts(text, words))
        for text, score, corners, words in zip(texts, scores, boxes, details, strict=True)
    ]


def _join_spaced_digits(text: str) -> str:
    """Wide print is read as "2 0 , 0 0 0". Single digits in a row belong to one number."""
    return re.sub(r"(?<![\w.,])\d(?: [\d.,](?![\w.,])){2,}", lambda match: match.group().replace(" ", ""), text)


def _parts(text: str, words) -> list[tuple[str, np.ndarray]]:
    """The position of each piece the model reports, when the pieces make up the whole line."""
    pieces = [(str(item[0]), np.asarray(item[2], dtype=float)) for item in words or () if item and item[2] is not None]
    joined = "".join(piece for piece, _ in pieces).replace(" ", "")
    return pieces if joined == text.replace(" ", "") else []


def _unread(image: Image.Image, rows: list[Row]) -> list[Row]:
    """Lines that were located but not read. The first model returns nothing for some Arabic lines."""
    boxes = getattr(_engine("latin")(_pixels(image), use_det=True, use_cls=False, use_rec=False), "boxes", None)
    if boxes is None:
        return []
    known = [row.corners.mean(axis=0) for row in rows]
    missing = []
    for box in np.asarray(boxes, dtype=float):
        centre, reach = box.mean(axis=0), 0.3 * np.ptp(box[:, 1])
        if not any(np.abs(centre - other).max() <= max(reach, 3) for other in known):
            missing.append(Row("", 0.0, box, []))
    return missing


def reread_arabic(image: Image.Image, rows: list[Row]) -> list[Row]:
    """Read lines again with the Arabic model where the first reading is unsure or too short for its box."""
    if not check_photo_reader().arabic:
        return rows
    better: list[Row] = []
    for row in rows + _unread(image, rows):
        across, down = _size(row.corners)
        if row.score >= 0.9 and len(row.text) >= 1.6 * across / down:
            better.append(row)
            continue
        crop = _cut(image, row.corners)
        text, score = _recognise("arabic", crop)
        if not _has_arabic(text) or score < min(row.score - 0.05, 0.6):
            better.append(row if row.text else Row(text, score, row.corners, []))
        elif not any(ch.isdigit() for ch in row.text):
            better.append(Row(text, score, row.corners, []))
        else:
            # An Arabic label with a number beside it. Neither model reads both, so each side is read alone.
            sides = _read_sides(crop, row)
            complete = any(ch.isdigit() for side in sides for ch in side.text)
            better += sides if complete else [Row(f"{text} {row.text}", min(score, row.score), row.corners, [])]
    return better


def _recognise(script: str, crop: Image.Image) -> tuple[str, float]:
    result = _engine(script)(_pixels(crop), use_det=False, use_cls=False, use_rec=True, return_word_box=False)
    if not getattr(result, "txts", None):
        return "", 0.0
    return str(result.txts[0]), float(result.scores[0])


def _read_sides(crop: Image.Image, row: Row) -> list[Row]:
    gap = _widest_gap(crop)
    if gap is None:
        return []
    sides = []
    for start, end in ((gap, 1.0), (0.0, gap)):
        part = crop.crop((round(start * crop.width), 0, round(end * crop.width), crop.height))
        arabic, latin = _recognise("arabic", part), _recognise("latin", part)
        text, score = arabic if _has_arabic(arabic[0]) or arabic[1] > latin[1] + 0.05 else latin
        if text.strip():
            top, bottom = row.corners[1] - row.corners[0], row.corners[2] - row.corners[3]
            first, last = row.corners[0], row.corners[3]
            corners = np.array([first + start * top, first + end * top, last + end * bottom, last + start * bottom])
            sides.append(Row(text, score, corners, []))
    return sides


def _ink(crop: Image.Image) -> np.ndarray:
    grey = np.asarray(crop.convert("L"), dtype=float)
    dark, light = np.percentile(grey, 2), np.percentile(grey, 90)
    if light - dark < 40:
        return np.zeros(grey.shape, dtype=bool)  # Too faint to tell print from paper.
    return grey < (dark + light) / 2


def tighten(image: Image.Image, rows: list[Row]) -> None:
    """Move the ends of each box to the print. The model leaves a margin of up to a line's height."""
    for row in rows:
        ink = _ink(_cut(image, row.corners))
        middle = ink[round(0.15 * ink.shape[0]) : round(0.85 * ink.shape[0]) or 1]
        inked = np.flatnonzero(middle.sum(axis=0) > 0.04 * len(middle))
        if not len(inked):
            continue
        width, height = ink.shape[1], ink.shape[0]
        start = inked[0] if inked[0] <= height else 0
        end = inked[-1] + 1 if width - inked[-1] - 1 <= height else width
        if end - start < 0.4 * width:
            continue
        first, second, third, fourth = row.corners
        a, b = start / width, end / width
        row.corners = np.array(
            [
                first + a * (second - first),
                first + b * (second - first),
                fourth + b * (third - fourth),
                fourth + a * (third - fourth),
            ]
        )


def _widest_gap(crop: Image.Image) -> float | None:
    """The middle of the widest blank stretch inside a line, as a fraction of its width."""
    ink = _ink(crop)
    middle = ink[round(0.15 * ink.shape[0]) : round(0.85 * ink.shape[0]) or 1]
    inked = np.flatnonzero(middle.sum(axis=0) > 0.04 * len(middle))
    if len(inked) < 2:
        return None
    steps = np.diff(inked)
    widest = int(steps.argmax())
    if steps[widest] < 0.2 * crop.height:
        return None
    return float((inked[widest] + inked[widest + 1]) / 2 / crop.width)


def _size(corners: np.ndarray) -> tuple[float, float]:
    across = max(np.linalg.norm(corners[1] - corners[0]), np.linalg.norm(corners[2] - corners[3]))
    down = max(np.linalg.norm(corners[3] - corners[0]), np.linalg.norm(corners[2] - corners[1]))
    return float(across), max(float(down), 1.0)


def readable(rows: list[Row]) -> list[Row]:
    """Leave out lines that are more likely noise than text."""
    return [row for row in rows if row.score >= _LEAST_CERTAIN]


def _has_arabic(text: str) -> bool:
    return sum(_ARABIC[0] <= ch <= _ARABIC[1] and unicodedata.category(ch) == "Lo" for ch in text) >= 2


def _cut(image: Image.Image, corners: np.ndarray) -> Image.Image:
    width, height = map(round, _size(corners))
    # Pillow wants the corners as upper left, lower left, lower right, upper right.
    quad = [float(v) for index in (0, 3, 2, 1) for v in corners[index]]
    return image.transform((max(width, 4), max(height, 4)), Image.Transform.QUAD, quad, Image.Resampling.BICUBIC)


def sideways(rows: list[Row]) -> bool:
    """Text boxes that are mostly taller than wide mean the page lies on its side."""
    long = [row for row in rows if len(row.text) >= 4]
    if not long:
        return False
    tall = sum(np.ptp(row.corners[:, 1]) > 1.4 * np.ptp(row.corners[:, 0]) for row in long)
    return tall > 0.6 * len(long)


def certainty(rows: list[Row]) -> float:
    """How well the picture reads this way up. Longer lines say more."""
    letters = sum(len(row.text) for row in rows)
    return sum(row.score * len(row.text) for row in rows) / letters if letters else 0.0


def tilt(rows: list[Row]) -> float:
    """The angle of the text lines in degrees. Positive means they fall to the right."""
    angles = []
    for row in rows:
        across = row.corners[1] - row.corners[0]
        if np.linalg.norm(across) > 6 * np.linalg.norm(row.corners[3] - row.corners[0]) * 0.5:
            angles.append(math.degrees(math.atan2(across[1], across[0])))
    return statistics.median(angles) if angles else 0.0


def words_from(rows: list[Row], page_number: int, turn) -> list[Word]:
    """Split lines into words. ``turn`` moves a point when the page is straightened."""
    words: list[Word] = []
    for row in rows:
        for text, corners in _split(row):
            token = normalize_token(text)
            if not token or not any(ch.isalnum() or ch in "$€£#&%" for ch in token):
                continue
            points = np.array([turn(x, y) for x, y in corners])
            (x0, y0), (x1, y1) = points.min(axis=0), points.max(axis=0)
            words.append(Word(token, float(x0), float(y0), float(x1), float(y1), page_number, round(row.score, 4)))
    return words


def _split(row: Row) -> list[tuple[str, np.ndarray]]:
    tokens = row.text.split()
    if len(tokens) <= 1:
        return [(row.text, row.corners)]
    if row.parts and not _has_arabic(row.text):
        found = _group(tokens, row.parts)
        if found:
            # The line's own box is more exact than the first and last positions the model gives.
            left, right = row.corners[:, 0].min(), row.corners[:, 0].max()
            return [
                (token, np.column_stack([corners[:, 0].clip(left, right), corners[:, 1]])) for token, corners in found
            ]
    # The model gives no positions here, so words share the line in proportion to their length.
    total = sum(len(token) for token in tokens) + len(tokens) - 1
    start, pieces = 0, []
    for token in tokens:
        a, b = start / total, (start + len(token)) / total
        if _has_arabic(row.text):
            a, b = 1 - b, 1 - a
        top, bottom = row.corners[1] - row.corners[0], row.corners[2] - row.corners[3]
        corners = np.array(
            [
                row.corners[0] + a * top,
                row.corners[0] + b * top,
                row.corners[3] + b * bottom,
                row.corners[3] + a * bottom,
            ]
        )
        pieces.append((token, corners))
        start += len(token) + 1
    return pieces


def _group(tokens: list[str], parts: list[tuple[str, np.ndarray]]) -> list[tuple[str, np.ndarray]] | None:
    """Join the model's pieces into the words that the spaces in its text define."""
    grouped, index = [], 0
    for token in tokens:
        text, corners = "", []
        while index < len(parts) and len(text) < len(token):
            text += parts[index][0].replace(" ", "")
            corners.append(parts[index][1])
            index += 1
        if text != token:
            return None
        every = np.concatenate(corners)
        x0, y0 = every.min(axis=0)
        x1, y1 = every.max(axis=0)
        grouped.append((token, np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])))
    return grouped
