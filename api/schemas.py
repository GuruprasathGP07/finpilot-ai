"""Pydantic response and request schemas forming the OpenAPI contract."""

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class HealthOut(BaseModel):
    status: str
    db: bool


class MetaOut(BaseModel):
    shop_name: str
    shop_state_code: str
    as_of_date: str
    data_source: str


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    supplier_id: str
    name: str
    gstin: str
    state_code: str
    state_name: str
    credit_days: int
    address: str
    layout_id: int


class LineItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_index: int
    description: str
    hsn_code: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    taxable_value: float | None = None
    gst_rate: float | None = None
    cgst: float | None = None
    sgst: float | None = None
    igst: float | None = None
    line_total: float | None = None
    confidences: dict[str, Any] = Field(default_factory=dict)


class BillSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    bill_id: str
    source_file: str | None = None
    invoice_number: str
    bill_date: date | None = None
    due_date: date | None = None
    supplier_id: str | None = None
    supplier_name: str
    supplier_gstin: str
    supplier_state_code: str | None = None
    buyer_gstin: str | None = None
    subtotal: float | None = None
    cgst_total: float | None = None
    sgst_total: float | None = None
    igst_total: float | None = None
    tax_total: float | None = None
    grand_total: float | None = None
    confidences: dict[str, Any] = Field(default_factory=dict)
    possibly_misread: bool = False
    extraction_mode: str | None = None
    model_name: str | None = None
    created_at: datetime


class BillDetailOut(BillSummaryOut):
    items: list[LineItemOut] = Field(default_factory=list)


class FindingEvidenceOut(BaseModel):
    summary: str
    values_compared: dict[str, Any] = Field(default_factory=dict)


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    error_type: str
    record_ids: list[str]
    evidence: FindingEvidenceOut
    status: Literal["open", "approved", "rejected"]
    decided_at: datetime | None = None
    created_at: datetime


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]


class SupplierBalanceOut(BaseModel):
    supplier_id: str
    supplier_name: str
    total_billed: float
    total_paid: float
    outstanding_balance: float
    open_records: list[str]


class DueThisWeekOut(BaseModel):
    bill_id: str
    invoice_number: str
    supplier_id: str | None = None
    supplier_name: str
    bill_date: str
    due_date: str
    days_until_due: int
    grand_total: float
    paid_amount: float
    remaining_due: float


class InvestigateOut(BaseModel):
    total_findings: int
    new_findings: int
    counts_by_type: dict[str, int]


class UploadBillOut(BaseModel):
    bill: BillDetailOut
    flags: list[str]
    possibly_misread: bool
    from_cache: bool
    investigation: InvestigateOut


class CitationOut(BaseModel):
    document: str
    section: str
    page: int
    excerpt: str


class AskIn(BaseModel):
    question: str = Field(min_length=1)
    thread_id: str | None = None


class AskOut(BaseModel):
    thread_id: str
    route: Literal["data", "problems", "gst", "unclear"]
    report: str
    citations: list[CitationOut] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    status: Literal["pending_approval", "refused", "unclear"]


class DecideIn(BaseModel):
    thread_id: str = Field(min_length=1)
    decision: Literal["approve", "reject"]


class DecideOut(BaseModel):
    thread_id: str
    status: Literal["approved", "rejected"]


class AgentRunOut(BaseModel):
    thread_id: str
    question: str
    route: str
    report: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    decision: str | None = None
    status: Literal["pending_approval", "approved", "rejected", "refused", "unclear"]
    created_at: datetime
    decided_at: datetime | None = None
