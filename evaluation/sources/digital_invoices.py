"""A few real and reference invoices as PDF, with labels their publishers use to test their own readers."""

import json
import re
import xml.etree.ElementTree as ElementTree

from evaluation.remote import fetch, quote
from evaluation.sources.base import Source
from evaluation.truth import TrueField, Truth

READER = "https://raw.githubusercontent.com/invoice-x/invoice2data/master/tests/compare"
CORPUS = "https://raw.githubusercontent.com/ZUGFeRD/corpus/031269e9c4f15dc1ce79da7e4b3f7dd5d294f059/ZUGFeRDv2/correct/FNFE-factur-x-examples"
# German and Dutch invoices are left out: DocuLens does not claim to read those languages.
_READER_FILES = [
    # (name, language, split). The first three were read while this benchmark was being built.
    ("SammyMaystoneLinesTest", "en", "dev"),
    ("AzureInterior", "en", "dev"),
    ("FlipkartInvoice", "en", "dev"),
    ("AmazonWebServices", "en", "test"),
    ("oyo", "en", "test"),
    ("free_fiber", "fr", "test"),
    ("NetpresseInvoice", "fr", "test"),
]
_CORPUS_FILES = ["Avoir_FR_type381_BASIC", "Facture_DOM_BASICWL", "Facture_FR_BASICWL", "Facture_UE_BASICWL"]


def select() -> list[dict]:
    return [
        {"id": f"digital-{name.lower()}", "url": f"{READER}/{name}.pdf", "language": language, "split": split}
        for name, language, split in _READER_FILES
    ] + [
        {"id": f"digital-{name.lower()}", "url": f"{CORPUS}/{quote(name)}.pdf", "language": "fr", "split": "dev"}
        for name in _CORPUS_FILES
    ]


def download(entries: list[dict]):
    for entry in entries:
        data = fetch(entry["url"])
        if entry["url"].startswith(READER):
            yield entry, data, json.loads(fetch(entry["url"].replace(".pdf", ".json")))[0]
        else:
            yield entry, data, _embedded_xml(data)


def _embedded_xml(data: bytes) -> dict:
    import pymupdf

    document = pymupdf.open(stream=data, filetype="pdf")
    root = ElementTree.fromstring(document.embfile_get("factur-x.xml"))
    ram = "{urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100}"

    def text(path: str) -> str | None:
        found = root.find(".//" + "/".join(f"{ram}{part}" for part in path.split("/")))
        return found.text if found is not None else None

    issued = next(e.text for e in root.iter() if e.tag.endswith("DateTimeString"))
    due = root.find(f".//{ram}SpecifiedTradePaymentTerms//{{*}}DateTimeString")
    summary = "SpecifiedTradeSettlementHeaderMonetarySummation"
    number = next(e.text for e in root.iter() if e.tag == f"{ram}ID" and re.match(r"(?:FA|AV)-", e.text or ""))
    return {
        "invoice_number": number,
        "date": f"{issued[:4]}-{issued[4:6]}-{issued[6:]}",
        "date_due": f"{due.text[:4]}-{due.text[4:6]}-{due.text[6:]}" if due is not None else None,
        "issuer": text("SellerTradeParty/Name"),
        "partner_name": text("BuyerTradeParty/Name"),
        "vat": text("SellerTradeParty/SpecifiedTaxRegistration/ID"),
        "currency": text("InvoiceCurrencyCode"),
        "amount_untaxed": float(text(f"{summary}/TaxBasisTotalAmount")),
        "amount_tax": float(text(f"{summary}/TaxTotalAmount")),
        "amount": float(text(f"{summary}/GrandTotalAmount")),
    }


def convert(entry: dict, data: dict) -> Truth:
    receipt = entry["id"].endswith("oyo")  # Headed "Payment receipt".
    names = {
        "invoice_number": "receipt_number" if receipt else "invoice_number",
        "date": "transaction_date" if receipt else "invoice_date",
        "date_due": "due_date",
        "issuer": "merchant" if receipt else "vendor_name",
        "vat": "tax_id",
        "currency": "currency",
        "amount_untaxed": "subtotal",
        "amount_tax": "tax_amount",
        "amount": "total_amount",
    }
    fields = {
        target: TrueField(data[name].lstrip("# ") if isinstance(data[name], str) else data[name], str(data[name]))
        for name, target in names.items()
        if data.get(name) is not None
    }
    if "avoir" in entry["id"]:
        # A credit note prints negative amounts. Its XML gives them as positive numbers with a type code.
        for name in ("subtotal", "tax_amount", "total_amount"):
            fields[name].alternatives.append(-fields[name].value)
    # In these labels "partner" is sometimes the seller, so it is only used where the format defines it.
    if entry["url"].startswith(CORPUS):
        fields["customer_name"] = TrueField(data["partner_name"], data["partner_name"])
    return Truth(
        id=entry["id"],
        source="digital",
        split=entry["split"],
        category="real_digital" if entry["url"].startswith(READER) else "public_synthetic",
        file=entry["file"],
        document_type="receipt" if receipt else "invoice",
        language=entry["language"],
        fields=fields,
        group="fnfe" if entry["url"].startswith(CORPUS) else entry["id"],
        provenance="invoice2data test expectations"
        if entry["url"].startswith(READER)
        else "Factur-X XML embedded in the PDF",
    )


DIGITAL = Source(
    name="digital",
    title="invoice2data tests and Factur-X examples (PDF invoices)",
    category="real_digital",
    licence="MIT and Apache-2.0 (the repositories). The invoices belong to their issuers.",
    licence_url="https://github.com/invoice-x/invoice2data/blob/master/LICENSE.txt",
    home="https://github.com/invoice-x/invoice2data and https://github.com/ZUGFeRD/corpus",
    notes="Very few documents. They show behaviour, not accuracy.",
    select=select,
    download=download,
    convert=convert,
    redistributable=False,
)
