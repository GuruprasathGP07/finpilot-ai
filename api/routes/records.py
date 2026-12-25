"""Suppliers, bills, balances, and due-this-week endpoints."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from api.auth.deps import require_active_user
from api.db.adapters import load_validation_inputs_from_db
from api.db.models import BillRow, SupplierRow
from api.db.session import get_db
from api.errors import APIError
from api.schemas import (
    BillDetailOut,
    BillSummaryOut,
    DueThisWeekOut,
    PaginatedResponse,
    SupplierBalanceOut,
    SupplierOut,
)
from validators.models import ValidatorConfig
from validators.queries import get_due_this_week, get_supplier_balances

router = APIRouter(tags=["records"], dependencies=[Depends(require_active_user)])


@router.get("/suppliers", response_model=PaginatedResponse[SupplierOut])
def list_suppliers(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SupplierOut]:
    """List suppliers with pagination."""
    total = db.scalar(select(func.count()).select_from(SupplierRow)) or 0
    rows = db.scalars(
        select(SupplierRow).order_by(SupplierRow.supplier_id).limit(limit).offset(offset)
    ).all()
    return PaginatedResponse(
        items=[SupplierOut.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get("/bills", response_model=PaginatedResponse[BillSummaryOut])
def list_bills(
    supplier_id: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BillSummaryOut]:
    """List bills with optional supplier and bill_date range filters."""
    stmt = select(BillRow)
    count_stmt = select(func.count()).select_from(BillRow)

    if supplier_id is not None:
        stmt = stmt.where(BillRow.supplier_id == supplier_id)
        count_stmt = count_stmt.where(BillRow.supplier_id == supplier_id)
    if date_from is not None:
        stmt = stmt.where(BillRow.bill_date >= date_from)
        count_stmt = count_stmt.where(BillRow.bill_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(BillRow.bill_date <= date_to)
        count_stmt = count_stmt.where(BillRow.bill_date <= date_to)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(BillRow.bill_date.desc().nullslast(), BillRow.bill_id)
        .limit(limit)
        .offset(offset)
    ).all()
    return PaginatedResponse(
        items=[BillSummaryOut.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get("/bills/{bill_id}", response_model=BillDetailOut)
def get_bill(bill_id: str, db: Session = Depends(get_db)) -> BillDetailOut:
    """Return a single bill with its line items and per-field confidence scores."""
    row = db.scalar(
        select(BillRow).options(selectinload(BillRow.items)).where(BillRow.bill_id == bill_id)
    )
    if row is None:
        raise APIError(404, "bill_not_found", f"Bill '{bill_id}' was not found.")
    return BillDetailOut.model_validate(row)


@router.get("/balances", response_model=PaginatedResponse[SupplierBalanceOut])
def list_balances(
    supplier_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SupplierBalanceOut]:
    """Return supplier balances computed by the Stage 3 deterministic query."""
    cfg = ValidatorConfig()
    inputs = load_validation_inputs_from_db(db)
    balances = get_supplier_balances(
        bills=inputs["bills"],
        ledger_entries=inputs["ledger_entries"],
        payments=inputs["payments"],
        suppliers=inputs["suppliers"],
        amount_tolerance=cfg.amount_tolerance,
    )
    if supplier_id is not None:
        balances = [b for b in balances if b["supplier_id"] == supplier_id]
    total = len(balances)
    page = balances[offset : offset + limit]
    return PaginatedResponse(
        items=[SupplierBalanceOut.model_validate(b) for b in page],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/due-this-week", response_model=PaginatedResponse[DueThisWeekOut])
def list_due_this_week(
    supplier_id: str | None = Query(default=None),
    window_days: int = Query(default=7, ge=1, le=90),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DueThisWeekOut]:
    """Return unpaid/partial bills due within window_days of as_of_date."""
    cfg = ValidatorConfig()
    inputs = load_validation_inputs_from_db(db)
    items = get_due_this_week(
        bills=inputs["bills"],
        ledger_entries=inputs["ledger_entries"],
        payments=inputs["payments"],
        suppliers=inputs["suppliers"],
        as_of_date=cfg.as_of_date,
        window_days=window_days,
        amount_tolerance=cfg.amount_tolerance,
    )
    if supplier_id is not None:
        items = [it for it in items if it["supplier_id"] == supplier_id]
    total = len(items)
    page = items[offset : offset + limit]
    return PaginatedResponse(
        items=[DueThisWeekOut.model_validate(it) for it in page],
        total=total,
        limit=limit,
        offset=offset,
    )
