"""One module per dataset. Each knows where its files are, and how its labels map to DocuLens fields."""

from evaluation.sources import contracts, digital_invoices, forms, layouts, orders, own, photos_ar, photos_id
from evaluation.sources.base import Source

SOURCES: dict[str, Source] = {
    source.name: source
    for source in [
        contracts.CUAD,
        photos_id.CORD,
        photos_ar.CORU,
        photos_ar.CORU_LINES,
        layouts.FATURA,
        digital_invoices.DIGITAL,
        orders.NORTHWIND,
        forms.XFUND,
        own.SAMPLES,
    ]
}
