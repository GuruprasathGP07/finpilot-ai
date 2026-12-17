"""Pydantic models for synthetic FinPilot AI data."""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field


class Supplier(BaseModel):
    supplier_id: str
    name: str
    gstin: str
    state_code: str
    state_name: str
    credit_days: Literal[7, 15]
    address: str
    layout_id: int = Field(ge=1, le=4)


class LineItem(BaseModel):
    description: str
    hsn_code: str
    quantity: int
    unit_price: float
    taxable_value: float
    gst_rate: float
    cgst: float
    sgst: float
    igst: float
    line_total: float


class Bill(BaseModel):
    bill_id: str
    pdf_filename: str
    invoice_number: str
    bill_date: date
    due_date: date
    supplier_id: str
    supplier_name: str
    supplier_gstin: str
    supplier_state_code: str
    supplier_address: str
    layout_id: int
    is_noisy_scan: bool
    items: list[LineItem]
    subtotal: float
    cgst_total: float
    sgst_total: float
    igst_total: float
    tax_total: float
    grand_total: float
    extra_note: str | None = None


class LedgerEntry(BaseModel):
    ledger_id: str
    bill_id: str | None
    invoice_number: str
    supplier_id: str
    entry_date: date
    due_date: date
    amount: float
    paid_amount: float
    status: Literal["paid", "unpaid", "partial"]


class Payment(BaseModel):
    payment_id: str
    bill_id: str
    supplier_id: str
    payment_date: date
    amount: float
    mode: Literal["UPI", "NEFT", "RTGS", "CHEQUE"]
    reference: str


class GSTR2BEntry(BaseModel):
    gstr2b_id: str
    supplier_gstin: str
    supplier_name: str
    invoice_number: str
    invoice_date: date
    taxable_value: float
    cgst: float
    sgst: float
    igst: float
    invoice_value: float


class GroundTruthRecord(BaseModel):
    id: str
    error_type: str
    details: dict[str, Any]


class EvalQuestion(BaseModel):
    question_id: str
    question: str
    answerable: bool
    expected_answer_summary: str
    expected_sources: list[str]
