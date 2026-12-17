"""Pydantic models for structured bill extraction with per-field confidence."""

from typing import Literal

from pydantic import BaseModel, Field


class ExtractedString(BaseModel):
    value: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class ExtractedFloat(BaseModel):
    value: float | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class ExtractedInt(BaseModel):
    value: int | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class ExtractedLineItem(BaseModel):
    description: ExtractedString
    hsn_code: ExtractedString
    quantity: ExtractedInt
    unit_price: ExtractedFloat
    taxable_value: ExtractedFloat
    gst_rate: ExtractedFloat
    cgst: ExtractedFloat
    sgst: ExtractedFloat
    igst: ExtractedFloat
    line_total: ExtractedFloat


class ExtractedBillSchema(BaseModel):
    invoice_number: ExtractedString
    bill_date: ExtractedString
    due_date: ExtractedString
    supplier_name: ExtractedString
    supplier_gstin: ExtractedString
    buyer_gstin: ExtractedString
    subtotal: ExtractedFloat
    cgst_total: ExtractedFloat
    sgst_total: ExtractedFloat
    igst_total: ExtractedFloat
    tax_total: ExtractedFloat
    grand_total: ExtractedFloat
    items: list[ExtractedLineItem] = Field(default_factory=list)


class BillExtractionRecord(BaseModel):
    bill_id: str
    pdf_filename: str
    file_hash: str
    mode: Literal["image", "text"]
    model_name: str
    extracted: ExtractedBillSchema
    tokens_in: int = 0
    tokens_out: int = 0
    latency_s: float = 0.0
    from_cache: bool = False
