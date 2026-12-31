"""Synthetic documents for tests. They differ on purpose from the bundled samples,
so passing them means the rules generalise beyond the documents they were tuned on.
All names and numbers are invented.
"""

from io import BytesIO

import pymupdf
from PIL import Image
from reportlab.lib.pagesizes import A4, letter
from reportlab.pdfgen import canvas

Placed = tuple[float, float, str] | tuple[float, float, str, float]


def pdf(*pages: list[Placed], size=A4, font="Helvetica") -> bytes:
    """Place text by distance from the top left, one list per page. An optional fourth value is the size."""
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=size, invariant=1)
    for page in pages:
        for x, y, text, *rest in page:
            c.setFont(font, rest[0] if rest else 10)
            c.drawString(x, size[1] - y, text)
        c.showPage()
    c.save()
    return buffer.getvalue()


def rasterise(data: bytes, dpi: int = 200, angle: float = 0.0) -> Image.Image:
    document = pymupdf.open(stream=data, filetype="pdf")
    pixmap = document[0].get_pixmap(dpi=dpi)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    document.close()
    return (
        image.rotate(angle, resample=Image.Resampling.BICUBIC, expand=angle % 90 == 0, fillcolor="white")
        if angle
        else image
    )


def encode(image: Image.Image, fmt: str, **options) -> bytes:
    buffer = BytesIO()
    image.save(buffer, fmt, **options)
    return buffer.getvalue()


def image_pdf(*images: Image.Image, dpi: int = 200) -> bytes:
    document = pymupdf.open()
    for image in images:
        page = document.new_page(width=image.width * 72 / dpi, height=image.height * 72 / dpi)
        page.insert_image(page.rect, stream=encode(image, "PNG"))
    data = document.tobytes()
    document.close()
    return data


def canadian_invoice() -> bytes:
    """Quantity first, two separate taxes, sender and recipient labelled From and To."""
    return pdf(
        [
            (50, 60, "TAX INVOICE", 20),
            (50, 100, "From"),
            (300, 100, "To"),
            (50, 115, "Pinegrove Landscaping Inc."),
            (300, 115, "Cedar Hollow Condominiums"),
            (50, 129, "88 Mill Lane"),
            (300, 129, "410 Lakeview Drive"),
            (50, 143, "Kelowna, BC V1Y 4N7"),
            (300, 143, "Vernon, BC V1T 2K9"),
            (50, 180, "Invoice #: PG/2026-0092"),
            (300, 180, "Issued: 14 Feb 2026"),
            (300, 196, "Payment due: 28 Feb 2026"),
            (50, 240, "Qty"),
            (100, 240, "Description"),
            (380, 240, "Price"),
            (470, 240, "Amount"),
            (50, 260, "6"),
            (100, 260, "Hedge trimming, per hour"),
            (380, 260, "55.00"),
            (470, 260, "330.00"),
            (50, 278, "2"),
            (100, 278, "Mulch delivery"),
            (380, 278, "145.50"),
            (470, 278, "291.00"),
            (50, 296, "1"),
            (100, 296, "Irrigation inspection"),
            (380, 296, "120.00"),
            (470, 296, "120.00"),
            (380, 330, "Subtotal"),
            (470, 330, "741.00"),
            (380, 346, "GST 5%"),
            (470, 346, "37.05"),
            (380, 362, "PST 7%"),
            (470, 362, "51.87"),
            (380, 382, "Amount due"),
            (470, 382, "$829.92"),
        ]
    )


def two_page_invoice() -> bytes:
    """A table that continues on a second page without repeating its heading."""
    first: list[Placed] = [
        (50, 60, "Kestrel Audio GmbH", 16),
        (430, 60, "Invoice", 18),
        (50, 80, "Lindenweg 12"),
        (50, 94, "10961 Berlin"),
        (380, 110, "Invoice no."),
        (470, 110, "K-5531"),
        (380, 125, "Date"),
        (470, 125, "2026-01-30"),
        (50, 130, "Customer: Hartmann Eventtechnik"),
        (50, 180, "Item"),
        (330, 180, "Quantity"),
        (410, 180, "Unit price"),
        (500, 180, "Total"),
    ]
    first += [
        cell
        for i in range(30)
        for cell in (
            (50, 200 + i * 19, f"Loudspeaker cable type {chr(65 + i % 26)}{i}"),
            (330, 200 + i * 19, "2"),
            (410, 200 + i * 19, "10,00"),
            (500, 200 + i * 19, "20,00"),
        )
    ]
    second: list[Placed] = [
        cell
        for i in range(4)
        for cell in (
            (50, 60 + i * 19, f"Stage microphone model {i + 1}"),
            (330, 60 + i * 19, "1"),
            (410, 60 + i * 19, "100,00"),
            (500, 60 + i * 19, "100,00"),
        )
    ]
    second += [
        (410, 150, "Net amount"),
        (500, 150, "1.000,00"),
        (410, 168, "VAT 19%"),
        (500, 168, "190,00"),
        (410, 190, "Total incl. VAT"),
        (500, 190, "1.190,00 €"),
    ]
    return pdf(first, second)


def french_order() -> bytes:
    return pdf(
        [
            (50, 60, "BON DE COMMANDE", 18),
            (50, 90, "Commande n° : BC-2026-044"),
            (50, 106, "Date de commande : 3 mars 2026"),
            (50, 122, "Date de livraison : 24 mars 2026"),
            (50, 160, "Acheteur"),
            (320, 160, "Fournisseur"),
            (50, 175, "Clinique des Glycines"),
            (320, 175, "Papeterie Lormont SAS"),
            (50, 189, "2 allée du Parc"),
            (320, 189, "19 rue Voltaire"),
            (50, 203, "33000 Bordeaux"),
            (320, 203, "33310 Lormont"),
            (50, 250, "Référence"),
            (130, 250, "Désignation"),
            (340, 250, "Quantité"),
            (410, 250, "Prix unitaire"),
            (500, 250, "Montant"),
            (50, 270, "PL-01"),
            (130, 270, "Classeurs à levier"),
            (340, 270, "50"),
            (410, 270, "2,40"),
            (500, 270, "120,00"),
            (50, 288, "PL-07"),
            (130, 288, "Ramettes A4"),
            (340, 288, "30"),
            (410, 288, "4,95"),
            (500, 288, "148,50"),
            (410, 330, "Total"),
            (500, 330, "268,50 €"),
        ]
    )


def cash_receipt() -> bytes:
    """United States till receipt: month-first date, cash and change."""
    return pdf(
        [
            (70, 40, "Bayside Hardware", 15),
            (60, 58, "1501 Shoreline Blvd"),
            (60, 72, "Tampa, FL 33602"),
            (20, 104, "Receipt #88120"),
            (150, 104, "03/27/2026 4:18 PM"),
            (20, 134, "Claw hammer"),
            (200, 134, "18.99"),
            (20, 148, "3 x Wood screws"),
            (200, 148, "11.97"),
            (20, 162, "Paint brush set"),
            (200, 162, "9.49"),
            (20, 190, "Subtotal"),
            (200, 190, "40.45"),
            (20, 204, "Sales tax 7.5%"),
            (200, 204, "3.03"),
            (20, 222, "Total"),
            (200, 222, "$43.48"),
            (20, 240, "Cash"),
            (200, 240, "50.00"),
            (20, 254, "Change due"),
            (200, 254, "6.52"),
            (50, 284, "Thank you for shopping with us"),
        ],
        size=(260, 330),
    )


def french_contract() -> bytes:
    lines = [
        "Entre la société Atelier Bruyère, dont le siège est situé 5 rue des Forges à Nantes, ci-après le Prestataire,",
        "et la société Domaine de Kervalan, dont le siège est situé à Vannes, ci-après le Client, il est convenu ce qui suit.",
        "",
        "Article 1 - Objet",
        "Le Prestataire assure l'entretien des jardins du Client.",
        "Article 2 - Durée",
        "Le présent contrat prend effet le 1er avril 2026 et court jusqu'au 31 mars 2027.",
        "Article 3 - Prix",
        "Le montant total du contrat est de 24 600,00 € hors taxes.",
        "Article 4 - Résiliation",
        "Chaque partie peut résilier le contrat avec un préavis de trois mois.",
        "Article 5 - Renouvellement",
        "Le contrat est renouvelé par tacite reconduction, sauf dénonciation deux mois avant son terme.",
    ]
    return pdf(
        [
            (50, 60, "Contrat de prestation de services", 17),
            *[(50, 100 + i * 17, line, 9.5) for i, line in enumerate(lines) if line],
        ]
    )


def french_claim() -> bytes:
    return pdf(
        [
            (50, 60, "Déclaration de sinistre", 18),
            (50, 80, "Assurance Mutuelle du Ponant"),
            (50, 120, "N° de sinistre : SIN-77410"),
            (300, 120, "N° de police : 4400 9921"),
            (50, 140, "Assuré : Solène Kermarrec"),
            (300, 140, "Date du sinistre : 11/01/2026"),
            (50, 160, "Date de déclaration : 13/01/2026"),
            (50, 195, "Circonstances du sinistre :"),
            (50, 210, "Une branche est tombée sur la toiture du garage pendant la tempête."),
            (50, 224, "Deux panneaux et la gouttière sont endommagés."),
            (50, 260, "Montant estimé : 1 940,00 €"),
        ]
    )


def plain_letter() -> bytes:
    return pdf(
        [
            (50, 60, "Minutes of the garden committee", 16),
            (50, 90, "The committee met on 6 May 2026 and agreed the planting plan for the summer."),
            (50, 106, "Volunteers will water the beds twice a week. The next meeting is on 3 June 2026."),
        ]
    )


def two_language_scan_pages() -> bytes:
    """First page digital, second page an image, as when a signed page is scanned back in."""
    digital = pymupdf.open(stream=plain_letter(), filetype="pdf")
    scan = pymupdf.open(stream=image_pdf(rasterise(cash_receipt(), 220)), filetype="pdf")
    digital.insert_pdf(scan)
    data = digital.tobytes()
    digital.close()
    scan.close()
    return data


def us_letter_invoice(date_text: str) -> bytes:
    return pdf(
        [
            (50, 60, "Quillfeather Printing Co", 16),
            (420, 60, "Invoice", 18),
            (50, 110, "Invoice number: QP-311"),
            (50, 126, f"Invoice date: {date_text}"),
            (50, 180, "Total due: 410.00"),
        ],
        size=letter,
    )
