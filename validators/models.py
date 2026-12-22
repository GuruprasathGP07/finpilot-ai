"""Pydantic models for deterministic Stage 3 validators and queries."""

from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from data_gen.config import AS_OF_DATE, SHOP_STATE_CODE


class Finding(BaseModel):
    """Structured validation finding produced by a plain-Python rule."""

    error_type: str
    record_ids: list[str]
    values_compared: dict[str, Any] = Field(default_factory=dict)
    evidence: str


class NormalizedLineItem(BaseModel):
    """Unified line-item representation for extracted and metadata bills."""

    description: str = ""
    hsn_code: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    taxable_value: float | None = None
    gst_rate: float | None = None
    cgst: float | None = None
    sgst: float | None = None
    igst: float | None = None
    line_total: float | None = None


class NormalizedBill(BaseModel):
    """Unified bill representation for extracted and metadata bills."""

    bill_id: str
    pdf_filename: str | None = None
    invoice_number: str = ""
    bill_date: date | None = None
    due_date: date | None = None
    supplier_id: str | None = None
    supplier_name: str = ""
    supplier_gstin: str = ""
    supplier_state_code: str | None = None
    items: list[NormalizedLineItem] = Field(default_factory=list)
    subtotal: float | None = None
    cgst_total: float | None = None
    sgst_total: float | None = None
    igst_total: float | None = None
    tax_total: float | None = None
    grand_total: float | None = None


class ValidatorConfig(BaseModel):
    """Configuration parameters for deterministic validation rules."""

    shop_state_code: str = SHOP_STATE_CODE
    as_of_date: date = AS_OF_DATE
    amount_tolerance: float = 1.0
    gst_rounding_tolerance: float = 1.0
    near_dup_similarity_threshold: float = 85.0
    near_dup_date_window_days: int = 7
    near_dup_total_tolerance: float = 5.0
    near_dup_total_rel_tolerance: float = 0.01
