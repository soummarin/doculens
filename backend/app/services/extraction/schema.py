"""What each document type contains.

This is the single definition of fields, labels, types and which fields are
required. The API publishes it, so the interface never repeats it.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.models.enums import DocumentType

SCHEMA_VERSION = "1.0"


class FieldType(StrEnum):
    TEXT = "text"
    MULTILINE = "multiline"
    DATE = "date"
    AMOUNT = "amount"
    CURRENCY = "currency"
    LINE_ITEMS = "line_items"
    TEXT_LIST = "text_list"
    CLAUSES = "clauses"
    DATED_NOTES = "dated_notes"


@dataclass(frozen=True)
class FieldSpec:
    name: str
    label: str
    type: FieldType = FieldType.TEXT
    required: bool = False
    group: str = "Details"
    hint: str | None = None


@dataclass(frozen=True)
class DocumentSchema:
    type: DocumentType
    label: str
    plural: str
    fields: tuple[FieldSpec, ...]
    # Which fields summarise the document in lists: (party, amount, reference, date).
    party_field: str | None = None
    amount_field: str | None = None
    reference_field: str | None = None
    date_field: str | None = None

    def field(self, name: str) -> FieldSpec | None:
        return next((spec for spec in self.fields if spec.name == name), None)

    @property
    def required(self) -> list[str]:
        return [spec.name for spec in self.fields if spec.required]


T = FieldType
_AMOUNTS = "Amounts"
_PARTIES = "Parties"

SCHEMAS: dict[DocumentType, DocumentSchema] = {
    schema.type: schema
    for schema in [
        DocumentSchema(
            DocumentType.INVOICE,
            "Invoice",
            "Invoices",
            (
                FieldSpec("invoice_number", "Invoice number", required=True),
                FieldSpec("invoice_date", "Invoice date", T.DATE, required=True),
                FieldSpec("due_date", "Due date", T.DATE),
                FieldSpec("payment_terms", "Payment terms"),
                FieldSpec("payment_status", "Payment status", hint="Only filled in when the document states it."),
                FieldSpec("vendor_name", "Vendor", required=True, group=_PARTIES),
                FieldSpec("vendor_address", "Vendor address", T.MULTILINE, group=_PARTIES),
                FieldSpec("tax_id", "Tax ID", group=_PARTIES),
                FieldSpec("customer_name", "Customer", group=_PARTIES),
                FieldSpec("customer_address", "Customer address", T.MULTILINE, group=_PARTIES),
                FieldSpec("currency", "Currency", T.CURRENCY, required=True, group=_AMOUNTS),
                FieldSpec("subtotal", "Subtotal", T.AMOUNT, group=_AMOUNTS),
                FieldSpec("discount", "Discount", T.AMOUNT, group=_AMOUNTS),
                FieldSpec("other_charges", "Shipping and other charges", T.AMOUNT, group=_AMOUNTS),
                FieldSpec("tax_amount", "Tax", T.AMOUNT, group=_AMOUNTS),
                FieldSpec("total_amount", "Total", T.AMOUNT, required=True, group=_AMOUNTS),
                FieldSpec("line_items", "Line items", T.LINE_ITEMS, group="Line items"),
            ),
            "vendor_name",
            "total_amount",
            "invoice_number",
            "invoice_date",
        ),
        DocumentSchema(
            DocumentType.RECEIPT,
            "Receipt",
            "Receipts",
            (
                FieldSpec("merchant", "Merchant", required=True),
                FieldSpec("receipt_number", "Receipt number"),
                FieldSpec("transaction_date", "Transaction date", T.DATE, required=True),
                FieldSpec("payment_method", "Payment method"),
                FieldSpec("currency", "Currency", T.CURRENCY, required=True, group=_AMOUNTS),
                FieldSpec("subtotal", "Subtotal", T.AMOUNT, group=_AMOUNTS),
                FieldSpec("discount", "Discount", T.AMOUNT, group=_AMOUNTS),
                FieldSpec("other_charges", "Shipping and other charges", T.AMOUNT, group=_AMOUNTS),
                FieldSpec("tax_amount", "Tax", T.AMOUNT, group=_AMOUNTS),
                FieldSpec("total_amount", "Total", T.AMOUNT, required=True, group=_AMOUNTS),
                FieldSpec("line_items", "Items purchased", T.LINE_ITEMS, group="Items purchased"),
            ),
            "merchant",
            "total_amount",
            "receipt_number",
            "transaction_date",
        ),
        DocumentSchema(
            DocumentType.PURCHASE_ORDER,
            "Purchase order",
            "Purchase orders",
            (
                FieldSpec("po_number", "PO number", required=True),
                FieldSpec("issue_date", "Issue date", T.DATE, required=True),
                FieldSpec("delivery_date", "Delivery date", T.DATE),
                FieldSpec("buyer", "Buyer", required=True, group=_PARTIES),
                FieldSpec("buyer_address", "Buyer address", T.MULTILINE, group=_PARTIES),
                FieldSpec("supplier", "Supplier", required=True, group=_PARTIES),
                FieldSpec("supplier_address", "Supplier address", T.MULTILINE, group=_PARTIES),
                FieldSpec("currency", "Currency", T.CURRENCY, group=_AMOUNTS),
                FieldSpec("total_amount", "Total", T.AMOUNT, required=True, group=_AMOUNTS),
                FieldSpec("line_items", "Line items", T.LINE_ITEMS, required=True, group="Line items"),
            ),
            "supplier",
            "total_amount",
            "po_number",
            "issue_date",
        ),
        DocumentSchema(
            DocumentType.CONTRACT,
            "Contract",
            "Contracts",
            (
                FieldSpec("contract_title", "Title", required=True),
                FieldSpec("parties", "Parties", T.TEXT_LIST, required=True),
                FieldSpec("effective_date", "Effective date", T.DATE, required=True, group="Term and value"),
                FieldSpec("end_date", "End date", T.DATE, group="Term and value"),
                FieldSpec(
                    "contract_value",
                    "Contract value",
                    T.AMOUNT,
                    group="Term and value",
                    hint="Only filled in when the contract states a total.",
                ),
                FieldSpec("currency", "Currency", T.CURRENCY, group="Term and value"),
                FieldSpec("renewal_terms", "Renewal terms", T.MULTILINE, group="Term and value"),
                FieldSpec("important_dates", "Dates mentioned", T.DATED_NOTES, group="Dates and clauses"),
                FieldSpec("clauses", "Relevant clauses", T.CLAUSES, group="Dates and clauses"),
            ),
            "parties",
            "contract_value",
            "contract_title",
            "effective_date",
        ),
        DocumentSchema(
            DocumentType.INSURANCE_CLAIM,
            "Insurance claim",
            "Insurance claims",
            (
                FieldSpec("claim_reference", "Claim reference", required=True),
                FieldSpec("policy_reference", "Policy reference", required=True),
                FieldSpec("claim_date", "Claim date", T.DATE),
                FieldSpec("insured_party", "Insured party", required=True),
                FieldSpec("incident_date", "Incident date", T.DATE, required=True, group="Incident"),
                FieldSpec("incident_description", "Description", T.MULTILINE, group="Incident"),
                FieldSpec("claimed_amount", "Amount claimed", T.AMOUNT, group="Incident"),
                FieldSpec("currency", "Currency", T.CURRENCY, group="Incident"),
                FieldSpec("supporting_information", "Supporting information", T.MULTILINE, group="Incident"),
            ),
            "insured_party",
            "claimed_amount",
            "claim_reference",
            "claim_date",
        ),
        DocumentSchema(
            DocumentType.OTHER,
            "Other",
            "Other documents",
            (
                FieldSpec("title", "Title"),
                FieldSpec("reference", "Reference"),
                FieldSpec("document_date", "Date", T.DATE),
                FieldSpec("important_dates", "Dates mentioned", T.DATED_NOTES),
            ),
            "title",
            None,
            "reference",
            "document_date",
        ),
    ]
}


def schema_for(document_type: str) -> DocumentSchema:
    return SCHEMAS[DocumentType(document_type)]
