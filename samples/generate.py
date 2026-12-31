"""Generate the fictional sample documents used by the demo and the tests.

    backend/.venv/bin/python samples/generate.py

Every company, person, address and amount here is invented. Each file says so in
its footer. The layouts differ on purpose: columns, sidebars, ruled tables,
borderless tables, date styles, currencies, languages and one deliberately
inconsistent total.
"""

import random
from io import BytesIO
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUTPUT = Path(__file__).parent / "documents"
NOTICE = "Fictional sample document created for DocuLens. Not a real transaction."


def new_canvas(path: Path | BytesIO, size=A4, title="Sample") -> canvas.Canvas:
    c = canvas.Canvas(str(path) if isinstance(path, Path) else path, pagesize=size, invariant=1)
    c.setTitle(title)
    c.setAuthor("DocuLens samples (fictional)")
    return c


def text_block(c, x, y, lines, font="Helvetica", size=9.5, leading=13.5, color=colors.black):
    c.setFillColor(color)
    for line in lines:
        c.setFont(font, size)
        c.drawString(x, y, line)
        y -= leading
    return y


def footer(c, width, text=NOTICE):
    c.setFont("Helvetica-Oblique", 7.5)
    c.setFillColor(colors.HexColor("#777777"))
    c.drawCentredString(width / 2, 22, text)


def invoice_us(path: Path) -> None:
    """US invoice: letterhead, two address columns, ruled table, long-form dates."""
    width, height = letter
    c = new_canvas(path, letter, "Invoice HP-20418")
    c.setFillColor(colors.HexColor("#1f3a4d"))
    c.rect(0, height - 14, width, 14, fill=1, stroke=0)
    text_block(c, 54, height - 62, ["Halden & Pryce Stationers LLC"], "Helvetica-Bold", 16)
    text_block(
        c, 54, height - 80, ["418 Larkspur Avenue, Suite 12", "Portland, OR 97205", "Tax ID: 84-5550173"], size=9
    )
    c.setFont("Helvetica-Bold", 24)
    c.setFillColor(colors.HexColor("#1f3a4d"))
    c.drawRightString(width - 54, height - 66, "INVOICE")

    c.setFillColor(colors.black)
    y = height - 140
    for label, value in [
        ("Invoice number:", "HP-20418"),
        ("Invoice date:", "March 4, 2026"),
        ("Due date:", "April 3, 2026"),
        ("Payment terms:", "Net 30"),
    ]:
        c.setFont("Helvetica", 9.5)
        c.drawRightString(width - 160, y, label)
        c.setFont("Helvetica-Bold", 9.5)
        c.drawRightString(width - 54, y, value)
        y -= 15

    text_block(c, 54, height - 140, ["Bill to"], "Helvetica-Bold", 9, color=colors.HexColor("#1f3a4d"))
    text_block(c, 54, height - 155, ["Lumen Ridge Consulting", "2200 Harbor Steps, Floor 7", "Seattle, WA 98101"])

    rows = [
        ["Description", "Qty", "Unit price", "Amount"],
        ["Recycled copier paper, A4, 80 gsm (box of 5)", "24", "$31.50", "$756.00"],
        ["Archive storage boxes, reinforced", "40", "$6.25", "$250.00"],
        ["Gel ink pens, black, pack of 12", "15", "$14.80", "$222.00"],
        ["Desk organiser, bamboo", "8", "$27.95", "$223.60"],
    ]
    table = Table(rows, colWidths=[282, 50, 80, 92])
    table.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
                ("FONT", (0, 1), (-1, -1), "Helvetica", 9.5),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("LINEBELOW", (0, 0), (-1, 0), 1, colors.HexColor("#1f3a4d")),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#c8d0d5")),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    table.wrapOn(c, width, height)
    table.drawOn(c, 54, height - 390)

    y = height - 420
    for label, value, bold in [
        ("Subtotal", "$1,451.60", False),
        ("Sales tax (8.25%)", "$119.76", False),
        ("Total due", "$1,571.36", True),
    ]:
        font = "Helvetica-Bold" if bold else "Helvetica"
        c.setFont(font, 11 if bold else 9.5)
        c.drawRightString(width - 150, y, label)
        c.drawRightString(width - 58, y, value)
        y -= 19
    text_block(
        c,
        54,
        130,
        ["Please include the invoice number with your payment.", "Questions: accounts@haldenpryce.example"],
        size=8.5,
    )
    footer(c, width)
    c.save()


def invoice_fr(path: Path) -> None:
    """French invoice: coloured sidebar, comma decimals, VAT, label above value."""
    width, height = A4
    c = new_canvas(path, A4, "Facture 2026-0117")
    side = 168
    c.setFillColor(colors.HexColor("#efe7dc"))
    c.rect(0, 0, side, height, fill=1, stroke=0)
    ink = colors.HexColor("#3b2f2a")
    text_block(c, 26, height - 60, ["Atelier Corbeau", "SARL"], "Times-Bold", 17, 20, ink)
    text_block(c, 26, height - 112, ["14 rue des Tanneurs", "69005 Lyon", "France"], "Times-Roman", 10.5, 14, ink)
    y = height - 190
    for label, value in [
        ("Facture n°", "2026-0117"),
        ("Date de facture", "15/03/2026"),
        ("Date d'échéance", "14/04/2026"),
        ("N° TVA", "FR32 555 019 874"),
    ]:
        c.setFillColor(colors.HexColor("#8a6f5c"))
        c.setFont("Times-Italic", 9.5)
        c.drawString(26, y, label)
        c.setFillColor(ink)
        c.setFont("Times-Bold", 11)
        c.drawString(26, y - 14, value)
        y -= 40

    left = side + 34
    c.setFont("Times-Roman", 30)
    c.setFillColor(ink)
    c.drawString(left, height - 70, "Facture")
    text_block(c, left, height - 112, ["Facturé à"], "Times-Italic", 10, color=colors.HexColor("#8a6f5c"))
    text_block(
        c,
        left,
        height - 127,
        ["Maison Verdier & Fils", "8 quai Saint-Vincent", "69001 Lyon"],
        "Times-Roman",
        11,
        14,
        ink,
    )
    rows = [
        ["Désignation", "Qté", "Prix unitaire HT", "Montant HT"],
        ["Reliure cuir pleine peau", "3", "240,00 €", "720,00 €"],
        ["Papier vergé 120 g, rame", "12", "18,50 €", "222,00 €"],
        ["Restauration de couverture", "1", "385,00 €", "385,00 €"],
    ]
    table = Table(rows, colWidths=[150, 34, 84, 76])
    table.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, 0), "Times-Italic", 9.5),
                ("FONT", (0, 1), (-1, -1), "Times-Roman", 10.5),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, ink),
                ("LINEBELOW", (0, -1), (-1, -1), 0.6, ink),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    table.wrapOn(c, width, height)
    table.drawOn(c, left - 6, height - 325)
    y = height - 355
    for label, value, bold in [
        ("Total HT", "1 327,00 €", False),
        ("TVA 20 %", "265,40 €", False),
        ("Total TTC", "1 592,40 €", True),
    ]:
        c.setFont("Times-Bold" if bold else "Times-Roman", 12 if bold else 10.5)
        c.drawRightString(left + 250, y, label)
        c.drawRightString(left + 332, y, value)
        y -= 19
    text_block(c, left, 150, ["Conditions de paiement : 30 jours nets, par virement."], "Times-Roman", 10, color=ink)
    footer(c, width + side, "Document fictif créé pour DocuLens. " + NOTICE)
    c.save()


def invoice_incomplete(path: Path) -> None:
    """Sterling invoice with no due date or tax number, and a total that does not add up."""
    width, height = A4
    c = new_canvas(path, A4, "Invoice 7731")
    text_block(c, 50, height - 60, ["TESSELLATE STUDIO"], "Courier-Bold", 14)
    text_block(c, 50, height - 78, ["Unit 4, Foundry Yard, Bristol BS1 6QF"], "Courier", 9)
    text_block(c, 50, height - 130, ["Invoice No. 7731"], "Courier-Bold", 12)
    text_block(c, 50, height - 148, ["Date 09.02.2026", "Customer Brightwater Fabrication Ltd"], "Courier", 10, 15)
    y = height - 215
    c.setFont("Courier-Bold", 10)
    c.drawString(50, y, "Item")
    c.drawString(330, y, "Hours")
    c.drawString(400, y, "Rate")
    c.drawString(480, y, "Total")
    c.setFont("Courier", 10)
    for name, qty, rate, total in [
        ("Brand guidelines, second draft", "18", "65.00", "1,170.00"),
        ("Packaging mock-ups", "11", "65.00", "715.00"),
        ("Print production check", "3", "80.00", "240.00"),
    ]:
        y -= 20
        c.drawString(50, y, name)
        c.drawString(330, y, qty)
        c.drawString(400, y, rate)
        c.drawString(480, y, total)
    y -= 40
    c.drawString(330, y, "Subtotal")
    c.drawString(480, y, "£2,125.00")
    y -= 18
    c.drawString(330, y, "VAT @ 20%")
    c.drawString(480, y, "£425.00")
    y -= 18
    c.setFont("Courier-Bold", 10)
    c.drawString(330, y, "TOTAL")
    c.drawString(480, y, "£2,505.00")
    footer(c, width)
    c.save()


def purchase_order(path: Path) -> None:
    """Canadian purchase order: boxed header grid, ISO dates, item codes."""
    width, height = letter
    c = new_canvas(path, letter, "Purchase order PO-88213")
    c.setFont("Helvetica-Bold", 18)
    c.drawString(48, height - 58, "Purchase Order")
    head = Table(
        [["PO Number", "Issue date", "Delivery date", "Currency"], ["PO-88213", "2026-01-19", "2026-02-27", "CAD"]],
        colWidths=[129] * 4,
        rowHeights=[18, 22],
    )
    head.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#555555")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6e9e4")),
                ("FONT", (0, 0), (-1, 0), "Helvetica", 8.5),
                ("FONT", (0, 1), (-1, 1), "Helvetica-Bold", 10.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    head.wrapOn(c, width, height)
    head.drawOn(c, 48, height - 118)
    text_block(c, 48, height - 148, ["Buyer"], "Helvetica-Bold", 9)
    text_block(c, 48, height - 162, ["Brightwater Fabrication Inc.", "77 Foundry Road", "Hamilton, ON L8L 4X2"])
    text_block(c, 318, height - 148, ["Supplier"], "Helvetica-Bold", 9)
    text_block(c, 318, height - 162, ["Norrvik Steel & Tool", "1250 Quai de la Marine", "Montréal, QC H3C 2N6"])
    rows = [
        ["Item code", "Description", "Quantity", "Unit price", "Line total"],
        ["NS-1040", "Cold-rolled steel sheet, 2 mm, 1.2 x 2.4 m", "60", "148.75", "8,925.00"],
        ["NS-2210", "Hex bolt M10 x 40, zinc plated, box of 100", "35", "22.40", "784.00"],
        ["NS-3307", "Cutting disc 230 mm, metal", "120", "4.15", "498.00"],
        ["NS-4102", "Welding wire ER70S-6, 15 kg spool", "18", "61.90", "1,114.20"],
        ["NS-5518", "Protective film, 500 mm x 100 m", "10", "38.00", "380.00"],
    ]
    table = Table(rows, colWidths=[62, 252, 56, 66, 80])
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6e9e4")),
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
                ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
            ]
        )
    )
    table.wrapOn(c, width, height)
    table.drawOn(c, 48, height - 350)
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(470, height - 378, "Order total")
    c.drawRightString(560, height - 378, "CAD 11,701.20")
    text_block(
        c,
        48,
        height - 430,
        ["Deliver to the loading dock between 07:00 and 15:00.", "Quote the PO number on every package."],
        size=9,
    )
    footer(c, width)
    c.save()


def contract(path: Path) -> None:
    """Two-page services agreement in running prose with numbered clauses."""
    body = ParagraphStyle("body", fontName="Times-Roman", fontSize=11, leading=15.5, alignment=TA_JUSTIFY, spaceAfter=8)
    heading = ParagraphStyle("heading", fontName="Times-Bold", fontSize=11.5, leading=15, spaceBefore=10, spaceAfter=4)
    title = ParagraphStyle("title", fontName="Times-Bold", fontSize=17, leading=22, alignment=1, spaceAfter=18)
    story = [
        Paragraph("Consulting Services Agreement", title),
        Paragraph(
            'This Consulting Services Agreement (the "Agreement") is entered into on 12 January 2026 between '
            'Lumen Ridge Consulting LLC, a limited liability company with offices at 2200 Harbor Steps, Seattle (the "Consultant"), and '
            'Oakmere Regional Library Trust, a charitable trust with offices at 9 Chapel Row, Bath (the "Client").',
            body,
        ),
    ]
    clauses = [
        (
            "1. Services",
            "The Consultant will review the Client's document retention practice, prepare a written assessment and "
            "train up to twelve members of staff. The work is described in full in Schedule A.",
        ),
        (
            "2. Term",
            "This Agreement takes effect on 1 February 2026 and will remain in force until 31 January 2027, "
            "unless it is ended earlier under clause 6.",
        ),
        (
            "3. Fees",
            "The total contract value is $48,500.00, payable in four equal instalments. The first instalment is due on "
            "15 February 2026. Travel is charged at cost and agreed in advance.",
        ),
        (
            "4. Renewal",
            "This Agreement will renew automatically for successive periods of twelve months unless either party gives "
            "written notice of at least sixty days before the end of the current period.",
        ),
        (
            "5. Confidentiality",
            "Each party will keep the other party's confidential information private and will use it only to "
            "perform this Agreement. This duty continues for three years after the Agreement ends.",
        ),
        (
            "6. Termination",
            "Either party may end this Agreement by giving thirty days' written notice. If a party commits a material "
            "breach and does not correct it within fifteen days of being told, the other party may end the Agreement at once.",
        ),
        (
            "7. Intellectual property",
            "Reports and training material prepared for the Client become the Client's property once the "
            "related fees have been paid. The Consultant keeps ownership of its general methods and tools.",
        ),
        (
            "8. Limitation of liability",
            "Neither party is liable for indirect or consequential loss. The Consultant's total liability "
            "is limited to the fees paid in the twelve months before the claim.",
        ),
        ("9. Governing law", "This Agreement is governed by the laws of the State of Washington."),
    ]
    for name, text in clauses:
        story += [Paragraph(name, heading), Paragraph(text, body)]
    story += [
        Spacer(1, 26),
        Table(
            [
                ["For the Consultant", "For the Client"],
                ["", ""],
                ["Ines Calloway, Managing Partner", "Rowan Achterberg, Director"],
                ["Date: 12 January 2026", "Date: 12 January 2026"],
            ],
            colWidths=[225, 225],
            rowHeights=[16, 34, 16, 16],
            style=TableStyle(
                [("FONT", (0, 0), (-1, -1), "Times-Roman", 10.5), ("LINEBELOW", (0, 1), (-1, 1), 0.5, colors.black)]
            ),
        ),
    ]

    def on_page(c, doc):
        footer(c, A4[0])
        c.drawRightString(A4[0] - 60, 36, f"Page {doc.page}")

    SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=66,
        rightMargin=66,
        topMargin=66,
        bottomMargin=60,
        title="Consulting Services Agreement",
        author="DocuLens samples (fictional)",
        invariant=1,
    ).build(story, onFirstPage=on_page, onLaterPages=on_page)


def claim_form(target: BytesIO) -> None:
    """Insurance claim form, later turned into a scan."""
    width, height = A4
    c = new_canvas(target, A4, "Claim form")
    c.setFont("Helvetica-Bold", 17)
    c.drawString(50, height - 62, "Property Insurance Claim Form")
    c.setFont("Helvetica", 10)
    c.drawString(50, height - 80, "Oakmere Mutual Insurance Society")
    c.setLineWidth(1)
    c.line(50, height - 92, width - 50, height - 92)
    y = height - 122
    rows = [
        ("Claim number", "OM-2026-004417", "Policy number", "HP 7720 1185"),
        ("Date of claim", "21 February 2026", "Date of loss", "17 February 2026"),
        ("Policyholder", "Marguerite Ostrander", "Telephone", "01225 555 0142"),
    ]
    for label_a, value_a, label_b, value_b in rows:
        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#444444"))
        c.drawString(50, y, label_a)
        c.drawString(310, y, label_b)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(50, y - 16, value_a)
        c.drawString(310, y - 16, value_b)
        c.setLineWidth(0.4)
        c.line(50, y - 23, 285, y - 23)
        c.line(310, y - 23, width - 50, y - 23)
        y -= 48
    c.setFont("Helvetica", 9)
    c.drawString(50, y, "Description of incident")
    y = text_block(
        c,
        50,
        y - 17,
        [
            "A supply pipe burst in the first floor bathroom overnight. Water came",
            "through the ceiling of the study below and damaged the oak floor, a desk",
            "and two shelves of books. The mains supply was turned off at 06:40.",
        ],
        "Helvetica",
        11,
        16,
    )
    y -= 14
    c.setFont("Helvetica", 9)
    c.drawString(50, y, "Amount claimed")
    c.setFont("Helvetica-Bold", 13)
    c.drawString(50, y - 19, "£3,860.00")
    y -= 48
    c.setFont("Helvetica", 9)
    c.drawString(50, y, "Supporting documents")
    text_block(c, 50, y - 17, ["Plumber's report, 6 photographs, repair estimate"], "Helvetica", 11)
    footer(c, width)
    c.save()


def receipt(target: BytesIO) -> None:
    """Till receipt, later turned into a photo-like image."""
    width, height = 80 * mm, 150 * mm
    c = new_canvas(target, (width, height), "Receipt")
    center = width / 2
    c.setFont("Courier-Bold", 13)
    c.drawCentredString(center, height - 32, "CAFE MARLOWE")
    c.setFont("Courier", 8.5)
    c.drawCentredString(center, height - 46, "31 Weaver Street, Dublin 8")
    c.drawCentredString(center, height - 58, "Tel 01 555 0188")
    y = height - 84
    for left, right in [("Receipt no: 004821", ""), ("Date: 22/02/2026", "10:47")]:
        c.drawString(16, y, left)
        c.drawRightString(width - 16, y, right)
        y -= 13
    c.setDash(2, 2)
    c.line(16, y + 3, width - 16, y + 3)
    y -= 12
    for name, amount in [
        ("2 x Flat white", "7.60"),
        ("Almond croissant", "3.90"),
        ("Soup of the day", "6.50"),
        ("Sparkling water", "2.80"),
    ]:
        c.drawString(16, y, name)
        c.drawRightString(width - 16, y, amount)
        y -= 13
    c.line(16, y + 3, width - 16, y + 3)
    y -= 12
    for name, amount in [("Subtotal", "18.32"), ("VAT 13.5%", "2.48")]:
        c.drawString(16, y, name)
        c.drawRightString(width - 16, y, amount)
        y -= 13
    c.setFont("Courier-Bold", 11)
    c.drawString(16, y - 3, "TOTAL")
    c.drawRightString(width - 16, y - 3, "€20.80")
    y -= 24
    c.setFont("Courier", 8.5)
    c.drawString(16, y, "Paid by Visa card")
    c.drawRightString(width - 16, y, "**** 4417")
    c.drawCentredString(center, y - 30, "Thank you for your visit")
    c.setFont("Courier", 6)
    c.drawCentredString(center, 16, "Fictional sample created for DocuLens")
    c.save()


ARABIC_INVOICE = """
<div dir="rtl" style="font-family: sans-serif; font-size: 13px; line-height: 1.7">
  <p style="font-size: 24px; font-weight: bold; margin: 0 0 6px 0">فاتورة</p>
  <p style="margin: 0 0 22px 0">شركة الواحة للتجهيزات المكتبية</p>
  <p style="margin: 0">رقم الفاتورة: 5602</p>
  <p style="margin: 0">تاريخ الفاتورة: 18/03/2026</p>
  <p style="margin: 0">تاريخ الاستحقاق: 17/04/2026</p>
  <p style="margin: 0 0 22px 0">العميل: مؤسسة النخيل للاستشارات</p>
  <p style="margin: 0">المجموع الفرعي: 84000.00</p>
  <p style="margin: 0">الضريبة: 15960.00</p>
  <p style="margin: 0 0 22px 0">المبلغ الإجمالي: 99960.00 DZD</p>
  <p style="font-size: 9px; color: #666">وثيقة تجريبية خيالية. {notice}</p>
</div>
"""


def arabic_invoice(target: BytesIO) -> None:
    """Arabic invoice. MuPDF shapes the text, then it is rasterised so OCR has to read it."""
    document = pymupdf.open()
    page = document.new_page(width=A4[0], height=A4[1])
    page.insert_htmlbox(pymupdf.Rect(60, 60, A4[0] - 60, A4[1] - 60), ARABIC_INVOICE.format(notice=NOTICE))
    target.write(document.tobytes())
    document.close()


def rasterise(
    pdf: bytes, dpi: int, *, angle: float, noise: float, blur: float, seed: int, paper=(250, 248, 243)
) -> Image.Image:
    """Make a clean page look scanned: slight tilt, paper tint, softness and sensor noise."""
    document = pymupdf.open(stream=pdf, filetype="pdf")
    pixmap = document[0].get_pixmap(dpi=dpi)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    document.close()
    image = image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor="white")
    image = image.filter(ImageFilter.GaussianBlur(blur))
    pixels = np.asarray(image, dtype=np.float32) * (np.array(paper, dtype=np.float32) / 255)
    pixels += np.random.default_rng(seed).normal(0, noise, pixels.shape[:2])[..., None]
    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))


def image_to_pdf(image: Image.Image, path: Path, dpi: int) -> None:
    """Wrap a picture in a PDF that holds no text, the way an office scanner does."""
    buffer = BytesIO()
    image.save(buffer, "JPEG", quality=82)
    size = (image.width * 72 / dpi, image.height * 72 / dpi)
    c = new_canvas(path, size, "Scanned claim form")
    c.drawImage(ImageReader(buffer), 0, 0, *size)
    c.save()


def main() -> None:
    random.seed(7)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    invoice_us(OUTPUT / "invoice-halden-pryce.pdf")
    invoice_fr(OUTPUT / "facture-atelier-corbeau.pdf")
    invoice_incomplete(OUTPUT / "invoice-tessellate-7731.pdf")
    purchase_order(OUTPUT / "purchase-order-88213.pdf")
    contract(OUTPUT / "consulting-services-agreement.pdf")

    buffer = BytesIO()
    claim_form(buffer)
    image_to_pdf(
        rasterise(buffer.getvalue(), 200, angle=1.1, noise=7, blur=0.6, seed=11), OUTPUT / "claim-form-scan.pdf", 200
    )
    buffer = BytesIO()
    receipt(buffer)
    rasterise(buffer.getvalue(), 220, angle=-0.7, noise=9, blur=0.7, seed=5, paper=(246, 243, 236)).save(
        OUTPUT / "receipt-cafe-marlowe.png", optimize=True
    )
    buffer = BytesIO()
    arabic_invoice(buffer)
    rasterise(buffer.getvalue(), 200, angle=0, noise=4, blur=0.4, seed=3).convert("L").save(
        OUTPUT / "invoice-al-waha.tiff", compression="tiff_lzw"
    )
    for path in sorted(OUTPUT.iterdir()):
        print(f"{path.stat().st_size / 1024:8.1f} KB  {path.name}")


if __name__ == "__main__":
    main()
