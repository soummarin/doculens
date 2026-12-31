"""OCR: with the real engine where it matters, and without it to test the fallbacks."""

import numpy as np
import pytest
from PIL import Image

from app.services.layout import Word
from app.services.ocr import engine as ocr
from app.services.ocr.engine import OcrEngine, OcrStatus, estimate_skew
from tests import factories
from tests.conftest import SAMPLES


def fields_of(workspace: dict) -> dict:
    return {item["name"]: item["value"] for item in workspace["fields"]}


@pytest.mark.ocr
def test_scanned_pdf_is_straightened_and_read(processed) -> None:
    result = processed((SAMPLES / "claim-form-scan.pdf").read_bytes(), "claim.pdf")
    page = result["pages"][0]
    assert page["method"] == "ocr" and page["straightened"] and page["ocr_confidence"] > 0.85
    found = fields_of(result)
    assert found["claim_reference"] == "OM-2026-004417"
    assert found["policy_reference"] == "HP 7720 1185"
    assert (found["claim_date"], found["incident_date"]) == ("2026-02-21", "2026-02-17")
    assert (found["claimed_amount"], found["currency"]) == (3860, "GBP")
    assert "supply pipe burst" in found["incident_description"]


@pytest.mark.ocr
def test_photographed_receipt(processed) -> None:
    result = processed((SAMPLES / "receipt-cafe-marlowe.png").read_bytes(), "receipt.png")
    found = fields_of(result)
    assert result["document"]["document_type"] == "receipt"
    assert found["merchant"] == "CAFE MARLOWE"
    assert (found["subtotal"], found["tax_amount"], found["total_amount"], found["currency"]) == (
        18.32,
        2.48,
        20.8,
        "EUR",
    )
    assert len(found["line_items"]) == 4


@pytest.mark.ocr
def test_arabic_scan(processed) -> None:
    result = processed((SAMPLES / "invoice-al-waha.tiff").read_bytes(), "arabic.tiff")
    found = fields_of(result)
    assert result["language"] == "ar"
    assert (found["invoice_number"], found["invoice_date"], found["due_date"]) == ("5602", "2026-03-18", "2026-04-17")
    assert (found["subtotal"], found["tax_amount"], found["total_amount"], found["currency"]) == (
        84000,
        15960,
        99960,
        "DZD",
    )


@pytest.mark.ocr
def test_french_scan(processed) -> None:
    printed = (SAMPLES / "facture-atelier-corbeau.pdf").read_bytes()
    result = processed(factories.encode(factories.rasterise(printed, angle=0.8), "PNG"), "facture.png")
    found = fields_of(result)
    assert result["language"] == "fr" and result["pages"][0]["method"] == "ocr"
    assert (found["invoice_number"], found["total_amount"], found["currency"]) == ("2026-0117", 1592.4, "EUR")
    assert "Corbeau" in found["vendor_name"]


@pytest.mark.ocr
def test_only_scanned_pages_go_through_ocr(processed) -> None:
    pages = processed(factories.two_language_scan_pages(), "mixed.pdf")["pages"]
    assert [page["method"] for page in pages] == ["native", "ocr"]


@pytest.mark.ocr
def test_sideways_page_is_turned_upright(workspace) -> None:
    image = factories.rasterise(factories.french_claim(), 200).rotate(90, expand=True)
    result = OcrEngine(["en", "fr"]).read(image, 1)
    assert result.page.height > result.page.width
    assert "SIN-77410" in result.page.text


@pytest.mark.ocr
def test_ocr_values_lose_confidence_in_proportion_to_word_certainty(processed) -> None:
    result = processed((SAMPLES / "claim-form-scan.pdf").read_bytes(), "claim.pdf")
    reference = next(f for f in result["fields"] if f["name"] == "claim_reference")
    penalty = next(f for f in reference["confidence_factors"] if f["code"] == "ocr_quality")
    assert penalty["effect"] < 0


@pytest.mark.ocr
def test_blank_page_fails_with_an_explanation(processed) -> None:
    result = processed(factories.encode(Image.new("RGB", (900, 1200), "white"), "PNG"), "blank.png")
    assert result["document"]["status"] == "failed"
    assert "No readable text" in result["document"]["error_message"]
    assert result["attempts"][0]["error_code"] == "no_text"


@pytest.mark.parametrize("angle", [-2.0, 1.1, 3.0])
def test_skew_is_estimated_from_text_rows(angle: float) -> None:
    image = factories.rasterise(factories.canadian_invoice(), 120, angle=-angle)
    assert estimate_skew(image) == pytest.approx(angle, abs=0.25)


def test_level_and_blank_pages_are_left_alone() -> None:
    assert estimate_skew(factories.rasterise(factories.canadian_invoice(), 120)) == 0
    assert estimate_skew(Image.new("RGB", (800, 1000), "white")) == 0


# ------------------------------------------------------------- without OCR


@pytest.fixture
def no_tesseract(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ocr, "find_tesseract", lambda: None)


def test_scan_without_tesseract_fails_with_instructions(no_tesseract, processed) -> None:
    result = processed((SAMPLES / "claim-form-scan.pdf").read_bytes(), "claim.pdf")
    assert result["document"]["status"] == "failed"
    assert result["attempts"][0]["error_code"] == "ocr_unavailable"
    assert "ocr-setup" in result["document"]["error_message"]


def test_native_pdf_does_not_need_tesseract(no_tesseract, processed) -> None:
    result = processed()
    assert result["document"]["status"] == "needs_review"
    assert result["warnings"] == []


@pytest.mark.parametrize("scan_first", [False, True])
def test_partly_scanned_pdf_keeps_what_it_can_and_warns(no_tesseract, processed, scan_first: bool) -> None:
    import pymupdf

    document = pymupdf.open(stream=factories.two_language_scan_pages(), filetype="pdf")
    if scan_first:
        document.move_page(1, 0)
    result = processed(document.tobytes(), "mixed.pdf")
    assert result["document"]["status"] == "needs_review"
    warning = next(w for w in result["warnings"] if w["code"] == "ocr_unavailable")
    assert f"Page {1 if scan_first else 2} " in warning["message"]


def test_missing_language_pack_is_reported(monkeypatch: pytest.MonkeyPatch, workspace) -> None:
    monkeypatch.setattr(ocr, "check_ocr", lambda: OcrStatus(True, "5.0", ["eng"]))
    engine = OcrEngine(["en", "fr"], requested_language="fr")
    assert engine._languages_for(None) == "eng"
    assert "French OCR language pack (fra) is not installed" in engine.warnings["fra"]["message"]


def test_arabic_pages_do_not_mix_in_french(monkeypatch: pytest.MonkeyPatch, workspace) -> None:
    monkeypatch.setattr(ocr, "check_ocr", lambda: OcrStatus(True, "5.0", ["eng", "fra", "ara"]))
    engine = OcrEngine(["en", "fr", "ar"])
    assert engine._languages_for("Arabic") == "ara+eng"
    assert engine._languages_for("Latin") == "eng+fra"


def test_contrast_of_a_sparse_page_keeps_its_text() -> None:
    """Less than one percent of ink used to be cut off together with the darkest percent of pixels."""
    page = np.full((1000, 1000), 222, dtype=np.uint8)
    page[500:510, 100:300] = 120
    stretched = np.asarray(ocr.stretch_contrast(Image.fromarray(page)))
    assert stretched[505, 200] < 20 and stretched[100, 100] > 235
    blank = Image.fromarray(np.full((50, 50), 240, dtype=np.uint8))
    assert ocr.stretch_contrast(blank) is blank


def test_only_grainy_pictures_are_smoothed() -> None:
    clean = np.full((400, 400), 255, dtype=np.uint8)
    clean[100:104, 50:350] = 0
    image = Image.fromarray(clean)
    assert ocr.remove_noise(image) is image
    grain = np.random.default_rng(1).normal(0, 60, clean.shape)
    noisy = Image.fromarray(np.clip(clean * 0.7 + 40 + grain, 0, 255).astype(np.uint8))
    assert np.asarray(ocr.remove_noise(noisy))[250:350].std() < 0.4 * np.asarray(noisy)[250:350].std()


@pytest.mark.ocr
@pytest.mark.parametrize("damage", ["tilted", "faint", "grainy"])
def test_damaged_arabic_page_is_still_read(workspace, damage: str) -> None:
    page = Image.open(SAMPLES / "invoice-al-waha.tiff").convert("L")
    page = page.resize((1654, round(page.height * 1654 / page.width)))
    if damage == "tilted":
        page = page.rotate(-8, expand=True, fillcolor=255, resample=Image.Resampling.BICUBIC)
    elif damage == "faint":
        page = page.point(lambda value: 200 + (value - 200) * 0.3)
    else:
        noise = np.random.default_rng(7).normal(0, 25, (page.height, page.width))
        page = Image.fromarray(np.clip(np.asarray(page) + noise, 0, 255).astype(np.uint8))
    text = OcrEngine(["en", "fr", "ar"]).read(page, 1).page.text
    assert "5602" in text and "99960" in text and "الفاتورة" in text


def test_a_misjudged_script_is_corrected_by_reading_again(monkeypatch: pytest.MonkeyPatch, workspace) -> None:
    engine = OcrEngine(["en", "fr", "ar"])
    engine.status = OcrStatus(True, "5", ["eng", "fra", "ara", "osd"])
    monkeypatch.setattr(engine, "_detect_orientation", lambda _image: (0, "Latin"))
    asked = []

    def recognise(_image, languages, number, _timeout):
        asked.append(languages)
        return [Word("المجموع", 0, 0, 50, 10, number, 0.9 if "ara" in languages else 0.2)]

    monkeypatch.setattr(engine, "_recognise", recognise)
    page = engine.read(Image.new("RGB", (300, 300), "white"), 1).page
    assert asked == ["eng+fra", "eng+fra+ara"] and page.ocr_confidence == 0.9


@pytest.mark.ocr
@pytest.mark.parametrize("mode", ["1", "I;16", "I", "F", "CMYK", "LA"])
def test_unusual_colour_formats_are_read(workspace, tmp_path, mode: str) -> None:
    """Faxes have one bit per pixel and some scanners write sixteen, which used to come out white."""
    page = Image.open(SAMPLES / "receipt-cafe-marlowe.png").convert("L")
    if mode == "1":
        page = page.point(lambda value: 255 if value > 140 else 0).convert("1")
    elif mode.startswith("I"):
        page = Image.fromarray(np.asarray(page).astype(np.uint16) * 257).convert(mode)
    else:
        page = page.convert(mode)
    path = tmp_path / ("page.png" if mode == "LA" else "page.tiff")
    page.save(path)
    text = OcrEngine(["en"]).read(ocr.read_image_frame(path, 0), 1).page.text
    assert "MARLOWE" in text and "18.32" in text


def _strokes(*places: tuple[int, int, int, int]) -> Image.Image:
    """Something with the shape and density of printed lines."""
    page = np.full((600, 800), 255, dtype=np.uint8)
    for left, top, right, bottom in places:
        page[top:bottom, left:right:4] = 0
    return Image.fromarray(page)


def test_a_line_without_words_is_noticed() -> None:
    lines = [(50, 50, 300, 70), (50, 100, 300, 120), (50, 150, 300, 170), (400, 100, 600, 120)]
    page = _strokes(*lines)
    read = [Word("word", x, top, x + 50, bottom, 1, 0.9) for x in range(50, 300, 50) for _, top, _, bottom in lines[:3]]
    assert [tuple(round(n, -1) for n in place) for place in ocr.find_unread_lines(page, read)] == [(400, 100, 600, 120)]
    everything = read + [Word("word", x, 100, x + 50, 120, 1, 0.9) for x in range(400, 600, 50)]
    assert ocr.find_unread_lines(page, everything) == []


def test_ruled_lines_and_specks_are_not_mistaken_for_text() -> None:
    page = np.asarray(_strokes((50, 50, 300, 70))).copy()
    page[200:203, 20:780] = 0
    page[300:304, 100:104] = 0
    read = [Word("word", x, 50, x + 50, 70, 1, 0.9) for x in range(50, 300, 50)]
    assert ocr.find_unread_lines(Image.fromarray(page), read) == []


@pytest.mark.ocr
def test_every_field_of_the_arabic_sample_is_found(processed) -> None:
    """The line with the company name was skipped by Tesseract after a change to the noise filter."""
    result = processed((SAMPLES / "invoice-al-waha.tiff").read_bytes(), "invoice-al-waha.tiff")
    found = {field["name"]: field["value"] for field in result["fields"]}
    assert found["vendor_name"] == "شركة الواحة للتجهيزات المكتبية"
    # The line must be there. Its letters differ between builds of Tesseract: the one of Ubuntu misreads two words.
    assert "النخيل" in found["customer_name"]
    assert (found["invoice_number"], found["currency"], found["total_amount"]) == ("5602", "DZD", 99960)
