"""The optional photo reader. Its geometry is tested everywhere, its models only where they are installed."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.services.ocr import photo
from app.services.ocr.engine import OcrEngine, OcrStatus, level_light, rotation
from app.services.ocr.photo import PhotoReaderStatus, Row
from tests import factories
from tests.conftest import SAMPLES


def row(text: str, x0: float, y0: float, x1: float, y1: float, score: float = 0.95) -> Row:
    return Row(text, score, np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=float), [])


def unchanged(x: float, y: float) -> tuple[float, float]:
    return x, y


def test_line_is_split_into_words_in_reading_order() -> None:
    words = photo.words_from([row("Total due 41.20", 100, 10, 250, 30)], 1, unchanged)
    assert [word.text for word in words] == ["Total", "due", "41.20"]
    assert [round(word.x0) for word in words] == [100, 160, 200]


def test_arabic_words_run_from_the_right() -> None:
    words = photo.words_from([row("المبلغ 5602", 100, 10, 210, 30)], 1, unchanged)
    label, number = words
    assert label.x0 > number.x1 and label.x1 == 210


def test_word_positions_from_the_model_are_preferred() -> None:
    line = row("Tea 8.40", 0, 0, 300, 20)
    line.parts = [
        ("Tea", np.array([[0, 0], [40, 0], [40, 20], [0, 20]])),
        ("8.40", np.array([[250, 0], [300, 0], [300, 20], [250, 20]])),
    ]
    assert [word.x0 for word in photo.words_from([line], 1, unchanged)] == [0, 250]


def test_spaced_digits_are_one_number() -> None:
    assert photo._join_spaced_digits("TOTAL 2 0 , 0 0 0") == "TOTAL 20,000"
    assert photo._join_spaced_digits("2 x 5 EUR") == "2 x 5 EUR"


def test_sideways_page_and_tilt() -> None:
    upright = [row("Subtotal", 0, 0, 100, 20), row("Total due", 0, 30, 110, 50)]
    assert not photo.sideways(upright)
    assert photo.sideways([row("Subtotal", 0, 0, 20, 100), row("Total due", 30, 0, 50, 110)])
    leaning = Row("Total due 41.20", 0.9, np.array([[0, 0], [200, 10.5], [199, 30.5], [-1, 20]]), [])
    assert photo.tilt([leaning]) == pytest.approx(3, abs=0.1)


def test_gap_between_an_arabic_label_and_its_number() -> None:
    crop = Image.new("L", (400, 40), "white")
    draw = ImageDraw.Draw(crop)
    draw.rectangle([10, 8, 90, 32], fill=0)
    draw.rectangle([300, 8, 390, 32], fill=0)
    assert photo._widest_gap(crop) == pytest.approx(195 / 400, abs=0.02)
    assert photo._widest_gap(Image.new("L", (400, 40), "white")) is None


def test_points_follow_the_page_when_it_is_straightened() -> None:
    image = Image.new("L", (400, 300), 255)
    ImageDraw.Draw(image).rectangle([296, 96, 304, 104], fill=0)
    dark = np.argwhere(np.asarray(image.rotate(7, resample=Image.Resampling.BICUBIC, fillcolor=255)) < 128)
    y, x = dark.mean(axis=0)
    assert rotation(400, 300, 7)(300, 100) == pytest.approx((x, y), abs=1)


def test_shadow_is_levelled_and_even_pages_are_left_alone() -> None:
    page = np.full((400, 400), 240, dtype=np.uint8)
    page[100:110, 50:350] = 20
    even = Image.fromarray(page)
    assert level_light(even) is even
    shaded = Image.fromarray((page * np.linspace(1.0, 0.35, 400)[None, :]).astype(np.uint8))
    levelled = np.asarray(level_light(shaded))
    assert levelled[300, 380] > 200 > 100 > levelled[105, 340]


def test_missing_reader_is_reported_and_tesseract_is_used(monkeypatch: pytest.MonkeyPatch, workspace) -> None:
    monkeypatch.setattr(photo.importlib.util, "find_spec", lambda _name: None)
    monkeypatch.setenv("DOCULENS_PHOTO_OCR", "auto")
    photo.check_photo_reader.cache_clear()
    status = photo.check_photo_reader()
    photo.check_photo_reader.cache_clear()
    assert not status.available and "ocr-setup --photos" in status.message


def test_changed_model_file_is_refused(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / photo.MODELS["arabic"][0]).write_bytes(b"not the model")
    monkeypatch.setattr(photo, "_folders", lambda: [tmp_path])
    photo._checked.cache_clear()
    assert photo._checked("arabic") is None
    photo._checked.cache_clear()


@pytest.fixture
def reader(monkeypatch: pytest.MonkeyPatch, workspace):
    monkeypatch.setenv("DOCULENS_PHOTO_OCR", "auto")
    from app.core.config import get_settings

    get_settings.cache_clear()
    photo.check_photo_reader.cache_clear()
    if not photo.check_photo_reader().available:
        pytest.skip("the optional photo reader is not installed")
    yield OcrEngine(["en", "fr", "ar"])
    photo.check_photo_reader.cache_clear()


@pytest.mark.photos
@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_reads_a_receipt_from_any_side(reader, turn: int) -> None:
    image = Image.open(SAMPLES / "receipt-cafe-marlowe.png").rotate(turn, expand=True)
    page = reader.read(image, 1).page
    assert "20.80" in page.text or "20,80" in page.text
    assert reader.name.startswith("rapidocr")


@pytest.mark.photos
def test_words_lie_where_they_are_printed(reader) -> None:
    image = factories.rasterise(factories.pdf([(100, 200, "Total due", 16), (400, 200, "41.20", 16)]), dpi=150)
    word = next(word for line in reader.read(image, 1).page.lines for word in line.words if "41.20" in word.text)
    scale = 150 / 72
    assert word.x0 == pytest.approx(400 * scale, abs=15) and word.y1 == pytest.approx(200 * scale, abs=15)


@pytest.mark.photos
def test_works_without_tesseract(reader) -> None:
    reader.status = OcrStatus(False, message="missing")
    assert "Total" in reader.read(factories.rasterise(factories.pdf([(100, 200, "Total due 41.20", 16)])), 1).page.text


@pytest.mark.photos
@pytest.mark.ocr
def test_clean_arabic_print_is_left_to_tesseract(reader) -> None:
    page = reader.read(Image.open(SAMPLES / "invoice-al-waha.tiff"), 1).page
    assert "99960" in page.text and "tesseract" in reader.name


def test_status_page_lists_the_reader(api) -> None:
    check = api.get("/api/v1/system/status").json()["photo_ocr"]
    assert check["status"] == "off" and "optional" in check["summary"]


def test_reader_status_defaults() -> None:
    assert PhotoReaderStatus(False).arabic is False
