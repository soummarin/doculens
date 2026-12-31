"""Controlled damage: the same known documents, spoiled one way at a time.

This is a stress test on generated pictures. It shows which kinds of damage DocuLens copes
with and where it stops. It is not a measure of accuracy on real photos.
"""

import io
import math
from collections.abc import Callable
from dataclasses import replace

import numpy as np
from PIL import Image, ImageFilter

from evaluation import paths, truth

DOCUMENTS = (
    "invoice-halden-pryce",
    "facture-atelier-corbeau",
    "receipt-cafe-marlowe",
    "claim-form-scan",
    "invoice-al-waha",
)


def _turn(degrees: float) -> Callable[[Image.Image], Image.Image]:
    return lambda im: im.rotate(-degrees, expand=True, resample=Image.Resampling.BICUBIC, fillcolor=(255, 255, 255))


def _resolution(dpi: int) -> Callable[[Image.Image], Image.Image]:
    def change(im: Image.Image) -> Image.Image:
        return im.resize((round(im.width * dpi / 200), round(im.height * dpi / 200)), Image.Resampling.LANCZOS)

    return change


def _contrast(share: float) -> Callable[[Image.Image], Image.Image]:
    return lambda im: im.point(lambda value: round(200 + (value - 200) * share))


def _noise(strength: float) -> Callable[[Image.Image], Image.Image]:
    def change(im: Image.Image) -> Image.Image:
        random = np.random.default_rng(7)
        noisy = np.asarray(im, dtype=float) + random.normal(0, strength, (im.height, im.width, 1))
        return Image.fromarray(np.clip(noisy, 0, 255).astype(np.uint8))

    return change


def _shadow(darkest: float) -> Callable[[Image.Image], Image.Image]:
    def change(im: Image.Image) -> Image.Image:
        across, down = np.meshgrid(np.linspace(0, 1, im.width), np.linspace(0, 1, im.height))
        light = 1 - (1 - darkest) * np.clip(across * 0.7 + down * 0.5, 0, 1)
        return Image.fromarray((np.asarray(im, dtype=float) * light[:, :, None]).astype(np.uint8))

    return change


def _jpeg(quality: int) -> Callable[[Image.Image], Image.Image]:
    def change(im: Image.Image) -> Image.Image:
        buffer = io.BytesIO()
        im.save(buffer, "JPEG", quality=quality)
        return Image.open(buffer).convert("RGB")

    return change


def _seen_from_the_side(im: Image.Image) -> Image.Image:
    """Perspective of a page photographed at an angle: the top edge is 8% narrower than the bottom."""
    inset = 0.04 * im.width
    source = [(0, 0), (im.width, 0), (im.width, im.height), (0, im.height)]
    target = [(inset, 0), (im.width - inset, 0), (im.width, im.height), (0, im.height)]
    rows = []
    for (x, y), (u, v) in zip(target, source, strict=True):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    values = np.linalg.solve(np.array(rows, dtype=float), np.array(source, dtype=float).reshape(8))
    return im.transform(
        im.size, Image.Transform.PERSPECTIVE, values, Image.Resampling.BICUBIC, fillcolor=(255, 255, 255)
    )


def _phone(im: Image.Image) -> Image.Image:
    return _jpeg(60)(_noise(8)(_shadow(0.5)(_seen_from_the_side(_turn(2)(im)).filter(ImageFilter.GaussianBlur(0.8)))))


CONDITIONS: dict[str, Callable[[Image.Image], Image.Image]] = {
    "clean, 200 dpi": lambda im: im,
    "clean, 150 dpi": _resolution(150),
    "clean, 100 dpi": _resolution(100),
    "clean, 72 dpi": _resolution(72),
    "turned 90°": _turn(90),
    "turned 180°": _turn(180),
    "turned 270°": _turn(270),
    "tilted 3°": _turn(3),
    "tilted 8°": _turn(8),
    "contrast 40%": _contrast(0.4),
    "contrast 15%": _contrast(0.15),
    "noise, moderate": _noise(25),
    "noise, strong": _noise(60),
    "blur, slight": lambda im: im.filter(ImageFilter.GaussianBlur(1.5)),
    "blur, strong": lambda im: im.filter(ImageFilter.GaussianBlur(3)),
    "shadow to 45% light": _shadow(0.45),
    "shadow to 20% light": _shadow(0.2),
    "JPEG quality 15": _jpeg(15),
    "seen from the side": _seen_from_the_side,
    "phone photo, all at once": _phone,
}


def build() -> list[tuple[str, truth.Truth]]:
    """Write the damaged pictures and return the condition and labels of each."""
    from app.services.pdf_extraction import reader

    folder = paths.DATA / "robustness"
    folder.mkdir(parents=True, exist_ok=True)
    jobs = []
    for record in truth.load(paths.DATA / "samples" / "truth.jsonl"):
        if record.id not in DOCUMENTS:
            continue
        path = paths.DATA / record.file
        if path.suffix == ".pdf":
            page = reader.render_page(path, 0, dpi=200)
        else:
            page = Image.open(path)
            page.seek(0)
            page = page.convert("RGB")
            # Every page starts at the same size, about that of A4 at 200 dpi.
            scale = 1654 / page.width if page.width > 1654 else 1.0
            page = page.resize((round(page.width * scale), round(page.height * scale)), Image.Resampling.LANCZOS)
        for number, (condition, damage) in enumerate(CONDITIONS.items()):
            name = f"{record.id}-{number:02}"
            target = folder / f"{name}.png"
            damage(page.convert("RGB")).save(target)
            jobs.append((condition, replace(record, id=name, source="robustness", file=f"robustness/{name}.png")))
    return jobs


def table(jobs: list[tuple[str, truth.Truth]], predictions: list[dict]) -> dict:
    from evaluation.score import score_fields

    result: dict[str, dict] = {condition: {"documents": {}} for condition in CONDITIONS}
    for (condition, record), prediction in zip(jobs, predictions, strict=True):
        rows = [row for row in score_fields(record, prediction) if row["outcome"] != "correctly_empty"]
        good = sum(row["outcome"] == "correct" for row in rows)
        wrong = sum(row["outcome"] in {"wrong", "invented"} for row in rows)
        result[condition]["documents"][record.id.rsplit("-", 1)[0]] = {"right": good, "wrong": wrong, "of": len(rows)}
    for item in result.values():
        members = item["documents"].values()
        total = sum(member["of"] for member in members)
        item["share_right"] = round(sum(member["right"] for member in members) / total, 4) if total else math.nan
        item["share_wrong"] = round(sum(member["wrong"] for member in members) / total, 4) if total else math.nan
    return result
