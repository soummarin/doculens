"""Local OCR with Tesseract.

The engine reports honestly what it can do: whether Tesseract runs at all, which
language packs are installed, and which requested ones are missing.
"""

import logging
import math
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pytesseract
from PIL import Image, ImageFilter, ImageOps
from pytesseract import Output

from app.core.config import PROJECT_ROOT, get_settings
from app.core.errors import ProcessingError
from app.services.layout import Page, Word, build_lines, normalize_token
from app.services.ocr import photo

logger = logging.getLogger("doculens.ocr")
_BROKEN_IMAGE = (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError)


@dataclass(frozen=True)
class OcrLanguage:
    code: str
    tesseract: str
    label: str
    script: str


# To support another language, add it here and install its .traineddata file.
LANGUAGES: dict[str, OcrLanguage] = {
    "en": OcrLanguage("en", "eng", "English", "Latin"),
    "fr": OcrLanguage("fr", "fra", "French", "Latin"),
    "ar": OcrLanguage("ar", "ara", "Arabic", "Arabic"),
}

INSTALL_HINT = "Run ./doculens ocr-setup, or install it with Homebrew: brew install tesseract tesseract-lang."


@dataclass
class OcrStatus:
    available: bool
    version: str | None = None
    languages: list[str] = field(default_factory=list)
    message: str | None = None


def _candidates() -> list[str]:
    configured = get_settings().tesseract_cmd
    if configured:
        return [configured]
    found = [str(PROJECT_ROOT / ".tools" / "tesseract" / "bin" / "tesseract"), shutil.which("tesseract")]
    found += ["/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract"]
    return [path for path in found if path]


def find_tesseract() -> str | None:
    return next((path for path in _candidates() if Path(path).is_file() and os.access(path, os.X_OK)), None)


def _tessdata_dir(command: str) -> Path | None:
    configured = get_settings().tessdata_dir
    if configured:
        return configured
    bundled = Path(command).resolve().parent.parent / "share" / "tessdata"
    return bundled if (bundled / "eng.traineddata").exists() else None


def _configure(command: str) -> None:
    pytesseract.pytesseract.tesseract_cmd = command
    directory = _tessdata_dir(command)
    if directory:
        os.environ["TESSDATA_PREFIX"] = str(directory)
    # Tesseract's own threading slows small pages down on Apple Silicon.
    os.environ.setdefault("OMP_THREAD_LIMIT", "2")


def check_ocr() -> OcrStatus:
    """Run the binary. Never report OCR as available because a file merely exists."""
    command = find_tesseract()
    if command is None:
        return OcrStatus(False, message=f"Tesseract is not installed. {INSTALL_HINT}")
    _configure(command)
    try:
        version = subprocess.run([command, "--version"], capture_output=True, text=True, timeout=10, check=True)
        listed = subprocess.run([command, "--list-langs"], capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("tesseract_check_failed", extra={"error_type": type(exc).__name__})
        return OcrStatus(False, message=f"Tesseract was found but does not start. {INSTALL_HINT}")
    match = re.search(r"tesseract\s+v?([\d.]+)", version.stdout + version.stderr)
    languages = [line.strip() for line in listed.stdout.splitlines()[1:] if line.strip()]
    return OcrStatus(True, match.group(1) if match else None, languages)


@dataclass
class OcrPageResult:
    page: Page
    image: Image.Image
    warnings: list[dict]
    # How the picture was straightened: quarter turns clockwise, then a small tilt. In degrees.
    turned: int = 0
    tilt: float = 0.0


class OcrEngine:
    """Reads page images. One instance serves one processing attempt."""

    def __init__(self, preferred_languages: list[str], requested_language: str | None = None) -> None:
        self.status = check_ocr()
        self.photo = photo.check_photo_reader()
        self.used: set[str] = set()
        self.requested = requested_language
        self.preferred = preferred_languages or ["en"]
        self.warnings: dict[str, dict] = {}

    @property
    def name(self) -> str:
        names = {"photo": f"rapidocr {self.photo.version}", "tesseract": f"tesseract {self.status.version}"}
        if "photo" in self.used:
            return " + ".join(names[key] for key in sorted(self.used))
        return f"tesseract {self.status.version}" if self.status.version else "tesseract"

    @property
    def available(self) -> bool:
        return self.status.available or self.photo.available

    def require_available(self) -> None:
        if not self.available:
            raise ProcessingError(
                "ocr_unavailable",
                f"This document is a scan or image and needs OCR. {self.status.message} Then process the document again.",
            )

    def _languages_for(self, script: str | None) -> str:
        wanted = [self.requested] if self.requested else list(self.preferred)
        if script and not self.requested:
            # Mixing Arabic and Latin models degrades both, so follow the script on the page.
            matching = [code for code in wanted if LANGUAGES[code].script == script]
            wanted = matching or wanted
        # English stays on: business documents carry Latin codes, amounts and email addresses.
        packs = [LANGUAGES[code].tesseract for code in wanted]
        if "eng" not in packs:
            packs.append("eng")

        missing = [p for p in packs if p not in self.status.languages]
        for pack in missing:
            label = next(lang.label for lang in LANGUAGES.values() if lang.tesseract == pack)
            self.warnings[pack] = {
                "code": "ocr_language_missing",
                "message": f"The {label} OCR language pack ({pack}) is not installed, so {label} text may be missing or wrong. {INSTALL_HINT}",
            }
        usable = [p for p in packs if p in self.status.languages]
        if not usable:
            raise ProcessingError(
                "ocr_language_missing",
                f"No OCR language pack is installed for this document ({', '.join(packs)}). {INSTALL_HINT}",
            )
        return "+".join(usable)

    def _detect_orientation(self, image: Image.Image) -> tuple[int, str | None]:
        """Return the clockwise rotation needed to make the page upright, and its script."""
        if "osd" not in self.status.languages:
            return 0, None
        sample = image.copy()
        sample.thumbnail((2000, 2000))
        try:
            found = pytesseract.image_to_osd(sample, output_type=Output.DICT, timeout=30, config="--psm 0")
        except (pytesseract.TesseractError, RuntimeError):
            return 0, None  # Too little text to judge.
        rotate = int(found.get("rotate", 0)) if float(found.get("orientation_conf", 0)) >= 2.0 else 0
        script = found.get("script") if float(found.get("script_conf", 0)) >= 1.0 else None
        return rotate, script

    def read(self, image: Image.Image, page_number: int) -> OcrPageResult:
        image = flatten(ImageOps.exif_transpose(image))
        if self.photo.available:
            result = self._read_photo(image, page_number)
            if result is not None:
                return self._better_for_arabic(image, page_number, result)
        self.require_available()
        self.used.add("tesseract")
        return self._read_page(image, page_number)

    def _better_for_arabic(self, image: Image.Image, page_number: int, photo_result: OcrPageResult) -> OcrPageResult:
        """Tesseract reads clean Arabic print better, the photo reader reads Arabic photos better.

        A page with much Arabic is therefore read by both, and the one that is sure of more text is kept.
        """
        text = photo_result.page.text
        arabic, latin = len(re.findall(r"[\u0621-\u064a]", text)), len(re.findall(r"[A-Za-z]", text))
        if arabic > 0.25 * (arabic + latin) and "ara" in self.status.languages:
            other = self._read_page(image, page_number)
            if _sure_characters(other.page) > _sure_characters(photo_result.page):
                self.used.add("tesseract")
                return other
        self.used.add("photo")
        return photo_result

    def _read_photo(self, image: Image.Image, page_number: int) -> OcrPageResult | None:
        """Read with the optional photo reader. ``None`` when it finds nothing, so Tesseract can try."""
        rows = photo.find_rows(image)
        turned = 0
        if photo.sideways(rows):
            options = [(degrees, image.rotate(-degrees, expand=True)) for degrees in (90, 270)]
            read = [(degrees, picture, photo.find_rows(picture)) for degrees, picture in options]
            turned, image, rows = max(read, key=lambda option: photo.certainty(option[2]))
        elif rows and photo.certainty(rows) < 0.85:
            flipped = image.rotate(180)
            other = photo.find_rows(flipped)
            if photo.certainty(other) > photo.certainty(rows) + 0.1:
                turned, image, rows = 180, flipped, other
        if not rows:
            return None
        if "ar" in ([self.requested] if self.requested else self.preferred):
            rows = photo.reread_arabic(image, rows)
        rows = photo.readable(rows)
        if not rows:
            return None
        photo.tighten(image, rows)
        angle = photo.tilt(rows)
        angle = angle if 0.3 <= abs(angle) <= 25 else 0.0
        turn = rotation(image.width, image.height, angle)
        words = photo.words_from(rows, page_number, turn)
        if angle:
            image = image.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False, fillcolor="white")
        confidences = [word.confidence for word in words if word.confidence is not None]
        page = Page(
            number=page_number,
            width=image.width,
            height=image.height,
            lines=build_lines(words, page_number, ocr=True),
            method="ocr",
            ocr_confidence=round(sum(confidences) / len(confidences), 4) if confidences else None,
            corrected_image=bool(turned or angle),
        )
        return OcrPageResult(page, image, list(self.warnings.values()), turned, angle)

    def _read_page(self, image: Image.Image, page_number: int) -> OcrPageResult:
        settings = get_settings()
        image = scale_for_ocr(image)

        prepared = prepare_for_ocr(image)
        rotate, script = self._detect_orientation(prepared)
        if rotate:
            image = image.rotate(-rotate, expand=True, fillcolor="white")
            prepared = prepared.rotate(-rotate, expand=True, fillcolor="white")
        angle = estimate_skew(prepared)
        if angle:
            image = image.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False, fillcolor="white")
            prepared = prepared.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False, fillcolor="white")
            if script is None:
                script = self._detect_orientation(prepared)[1]

        languages = self._languages_for(script)
        words = self._recognise(prepared, languages, page_number, settings.ocr_timeout_seconds)
        every = self._languages_for(None)
        if script and languages != every and _certainty(words) < 0.6:
            # The script may have been misjudged, which would leave out the right language.
            again = self._recognise(prepared, every, page_number, settings.ocr_timeout_seconds)
            if _certainty(again) > _certainty(words):
                words, languages = again, every
        words += self._read_missed(prepared, words, languages, page_number, settings.ocr_timeout_seconds)
        confidences = [w.confidence for w in words if w.confidence is not None]
        page = Page(
            number=page_number,
            width=image.width,
            height=image.height,
            lines=build_lines(words, page_number, ocr=True),
            method="ocr",
            ocr_confidence=round(sum(confidences) / len(confidences), 4) if confidences else None,
            corrected_image=bool(rotate or angle),
        )
        return OcrPageResult(page, image, list(self.warnings.values()), rotate, angle)

    def _read_missed(
        self, prepared: Image.Image, words: list[Word], languages: str, page_number: int, timeout: int
    ) -> list[Word]:
        found: list[Word] = []
        for left, top, right, bottom in find_unread_lines(prepared, words):
            margin = bottom - top
            corner = max(0, left - margin), max(0, top - margin // 2)
            piece = prepared.crop((*corner, right + margin, bottom + margin // 2))
            # What was skipped once is easily skipped again, so the line is shown in up to three ways.
            for mode, zoom in ((7, 1.5), (7, 1.0), (13, 1.5)):
                shown = piece.resize((round(piece.width * zoom), round(piece.height * zoom)), Image.Resampling.LANCZOS)
                line = self._ask_tesseract(shown, languages, mode, page_number, timeout)
                if _certainty(line) >= 0.6:
                    found += [
                        replace(
                            word,
                            x0=word.x0 / zoom + corner[0],
                            x1=word.x1 / zoom + corner[0],
                            y0=word.y0 / zoom + corner[1],
                            y1=word.y1 / zoom + corner[1],
                        )
                        for word in line
                    ]
                    break
        return found

    def _recognise(self, image: Image.Image, languages: str, page_number: int, timeout: int) -> list[Word]:
        best: list[Word] = []
        # Automatic layout first. Sparse pages (receipts, forms) sometimes need the
        # single-block mode, so try it when the first pass finds very little.
        for mode in (4, 6):
            words = self._ask_tesseract(image, languages, mode, page_number, timeout)
            if len(words) > len(best):
                best = words
            if len(best) >= 12:
                break
        return best

    def _ask_tesseract(
        self, image: Image.Image, languages: str, mode: int, page_number: int, timeout: int
    ) -> list[Word]:
        try:
            data = pytesseract.image_to_data(
                image,
                lang=languages,
                config=f"--psm {mode} -c preserve_interword_spaces=1",
                output_type=Output.DICT,
                timeout=timeout,
            )
        except RuntimeError as exc:
            if "timeout" in str(exc).lower():
                raise ProcessingError(
                    "ocr_timeout", f"OCR took longer than {timeout} seconds on page {page_number} and was stopped."
                ) from exc
            raise ProcessingError("ocr_failed", f"Tesseract could not read page {page_number}.") from exc
        return _words_from(data, page_number)


def find_unread_lines(prepared: Image.Image, words: list[Word], most: int = 12) -> list[tuple[int, int, int, int]]:
    """Places that look like a line of text but where nothing was recognised.

    Tesseract sometimes skips a whole line of a page it otherwise reads well. Nothing in its answer
    says so, which makes this worse than a misread word.
    """
    if len(words) < 5:
        return []
    ink = np.asarray(prepared) < 110
    height = float(np.median([word.height for word in words]))
    for word in words:
        pad = round(0.35 * height)
        ink[max(0, int(word.y0) - pad) : int(word.y1) + pad, max(0, int(word.x0) - pad) : int(word.x1) + pad] = False
    # Ruled lines and frames are long and thin. Rows and columns that are mostly ink belong to them.
    ink[ink.mean(axis=1) > 0.35, :] = False
    ink[:, ink.mean(axis=0) > 0.35] = False
    found = []
    for top, bottom in _runs(ink.sum(axis=1) >= 3, gap=max(2, round(0.2 * height))):
        if not 0.5 * height <= bottom - top <= 2.5 * height:
            continue
        for left, right in _runs(ink[top:bottom].any(axis=0), gap=round(1.5 * height)):
            density = ink[top:bottom, left:right].mean()
            if right - left >= 2.5 * height and 0.06 <= density <= 0.6:
                found.append((left, top, right, bottom))
    return found if len(found) <= most else []  # So many mean a photo or a pattern, not text.


def _runs(filled: np.ndarray, gap: int) -> list[tuple[int, int]]:
    """Stretches of True, joined across interruptions of at most ``gap``."""
    places = np.flatnonzero(filled)
    if not places.size:
        return []
    breaks = np.flatnonzero(np.diff(places) > gap + 1)
    starts, ends = np.r_[places[0], places[breaks + 1]], np.r_[places[breaks], places[-1]]
    return [(int(start), int(end) + 1) for start, end in zip(starts, ends, strict=True)]


def _certainty(words: list[Word]) -> float:
    letters = sum(len(word.text) for word in words)
    return sum((word.confidence or 0) * len(word.text) for word in words) / letters if letters else 0.0


def _sure_characters(page: Page) -> int:
    words = (word for line in page.lines for word in line.words if (word.confidence or 0) >= 0.6)
    return sum(len(re.findall(r"\w", word.text)) for word in words)


def _words_from(data: dict, page_number: int) -> list[Word]:
    words = []
    for i, raw in enumerate(data["text"]):
        token = normalize_token(raw)
        confidence = float(data["conf"][i])
        if not token or confidence < 20:
            continue
        # Rules and borders come back as runs of punctuation.
        if not re.search(r"\w", token) and token not in {"$", "€", "£", "#", "-", "&", "%"}:
            continue
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        words.append(Word(token, x, y, x + w, y + h, page_number, confidence / 100))
    return words


def flatten(image: Image.Image) -> Image.Image:
    """Ordinary colours, 8 bits each, with transparency on white. OCR reads transparent pixels as black."""
    if image.mode == "F" or image.mode.startswith("I"):
        # Pillow cuts 16-bit scans off at 255, which turns the whole page white.
        pixels = np.asarray(image, dtype=np.float32)
        pixels = pixels * (255 / max(255.0, float(pixels.max())))
        image = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
    if image.mode in {"RGBA", "LA", "PA"} or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def scale_for_ocr(image: Image.Image) -> Image.Image:
    """Tesseract wants capitals of about 25-35 px. Enlarge small photos, shrink huge scans."""
    longest, shortest = max(image.size), min(image.size)
    factor = 1.0
    if shortest < 1000:
        factor = min(2.5, 1000 / shortest)
    elif longest > 5000:
        factor = 5000 / longest
    if abs(factor - 1.0) < 0.05:
        return image
    size = (round(image.width * factor), round(image.height * factor))
    return image.resize(size, Image.Resampling.LANCZOS)


def level_light(gray: Image.Image) -> Image.Image:
    """Divide by the brightness of the paper, so shadows on a photo do not turn into black patches."""
    small = gray.resize((max(1, gray.width // 8), max(1, gray.height // 8)), Image.Resampling.BOX)
    paper = small.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(8))
    light = np.asarray(paper, dtype=np.float32)
    if np.percentile(light, 5) > 0.85 * np.percentile(light, 95):
        return gray  # Evenly lit, as scans are.
    background = np.asarray(paper.resize(gray.size, Image.Resampling.BILINEAR), dtype=np.float32)
    levelled = np.asarray(gray, dtype=np.float32) / np.maximum(background, 1) * 255
    return Image.fromarray(np.clip(levelled, 0, 255).astype(np.uint8))


def stretch_contrast(gray: Image.Image) -> Image.Image:
    """Make the paper white and the ink black.

    Photos want the darkest percent of pixels cut off. A page with only a few lines has less ink than
    that, and cutting off a percent would erase it, so there the very darkest pixels set the limit.
    """
    pixels = np.asarray(gray, dtype=np.float32)
    ink, dark, light = np.percentile(pixels, [0.05, 1, 99])
    if dark > light - 0.6 * (light - ink):
        dark = ink
    if light - dark < 25:
        return gray  # Nothing but paper, or too faint to tell apart from its texture.
    return Image.fromarray(np.clip((pixels - dark) * 255 / (light - dark), 0, 255).astype(np.uint8))


def remove_noise(gray: Image.Image) -> Image.Image:
    """Smooth grainy pictures only. On clean ones smoothing would blunt thin letters."""
    smooth = gray.filter(ImageFilter.MedianFilter(3))
    difference = np.abs(np.asarray(gray, dtype=np.int16) - np.asarray(smooth, dtype=np.int16))
    # Letters cover little of a page, so the typical difference between neighbours comes from the grain.
    grain = float(np.percentile(difference, 60))
    if grain >= 30:
        return gray.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(1.2))
    if grain >= 8:
        return smooth.filter(ImageFilter.GaussianBlur(0.8))
    return smooth if min(gray.size) > 1500 else gray


def prepare_for_ocr(image: Image.Image) -> Image.Image:
    return remove_noise(level_light(stretch_contrast(ImageOps.grayscale(image))))


def estimate_skew(image: Image.Image, limit: float = 10.0) -> float:
    """Find the small rotation that makes text rows sharpest, in degrees.

    Rows of text give a spiky horizontal ink profile when level and a flat one when
    tilted. Straightening matters because labels and values are matched by row.
    """
    sample = ImageOps.grayscale(image)
    sample.thumbnail((900, 900))
    ink = 255 - np.asarray(sample, dtype=np.float32)
    ink[ink < 90] = 0
    if ink.sum() == 0:
        return 0.0
    base = Image.fromarray(ink.astype(np.uint8))

    def sharpness(angle: float) -> float:
        rows = np.asarray(base.rotate(angle, resample=Image.Resampling.BILINEAR), dtype=np.float32).sum(axis=1)
        return float(np.square(np.diff(rows)).sum())

    # Each sharper guess narrows the search: every degree, then every half, then every tenth.
    rough = max(np.arange(-limit, limit + 0.01, 1.0), key=sharpness)
    coarse = max((rough - 0.5, rough, rough + 0.5), key=sharpness)
    fine = max(np.arange(coarse - 0.4, coarse + 0.41, 0.1), key=sharpness)
    if abs(fine) < 0.15 or sharpness(fine) < 1.05 * sharpness(0.0):
        return 0.0
    return round(float(fine), 2)


def rotation(width: float, height: float, angle: float) -> Callable[[float, float], tuple[float, float]]:
    """How a point moves when the page is turned counter-clockwise by ``angle`` degrees around its centre."""
    cosine, sine = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    cx, cy = width / 2, height / 2

    def turn(x: float, y: float) -> tuple[float, float]:
        dx, dy = x - cx, y - cy
        return dx * cosine + dy * sine + cx, -dx * sine + dy * cosine + cy

    return turn


def image_frame_count(path: Path) -> int:
    """TIFF files are often multi-page scans."""
    try:
        with Image.open(path) as source:
            return getattr(source, "n_frames", 1)
    except _BROKEN_IMAGE as exc:
        raise ProcessingError("image_unreadable", "This image is damaged and cannot be read.") from exc


def read_image_frame(path: Path, index: int) -> Image.Image:
    """Load one page. A long fax held in memory as a whole would need several gigabytes."""
    try:
        with Image.open(path) as source:
            if getattr(source, "n_frames", 1) > 1:
                source.seek(index)
            source.load()
            return source.copy()
    except _BROKEN_IMAGE as exc:
        raise ProcessingError("image_unreadable", f"Page {index + 1} of this image is damaged.") from exc
