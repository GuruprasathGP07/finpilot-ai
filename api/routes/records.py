"""Shop-scoped suppliers, bills (including file serving & review edits), ledger, payments, GSTR-2B, balances."""

from datetime import date, datetime, timezone
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from api.auth.deps import require_active_user
from api.db.models import (
    BillRow,
    GSTR2BEntryRow,
    LedgerEntryRow,
    PaymentRow,
    SupplierRow,
    UserRow,
)
from api.db.tenant import TenantRepository, get_tenant_repo
from api.errors import APIError
from api.routes.uploads import get_file_storage
from api.schemas import (
    BillDetailOut,
    BillEditOut,
    BillSummaryOut,
    BillUpdateIn,
    DueThisWeekOut,
    GSTR2BEntryOut,
    InvestigateOut,
    LedgerEntryCreateIn,
    LedgerEntryOut,
    LedgerEntryUpdateIn,
    PaginatedResponse,
    PaymentCreateIn,
    PaymentOut,
    PaymentUpdateIn,
    SupplierBalanceOut,
    SupplierCreateIn,
    SupplierOut,
    SupplierUpdateIn,
)
from api.services.investigate import run_investigation
from api.services.loader import is_possibly_misread
from api.services.storage import FileStorage
from api.settings import get_settings
from validators.checks import is_valid_gstin
from validators.queries import get_due_this_week, get_supplier_balances

router = APIRouter(tags=["records"], dependencies=[Depends(require_active_user)])

EDITABLE_BILL_FIELDS = (
    "invoice_number",
    "bill_date",
    "due_date",
    "supplier_name",
    "supplier_gstin",
    "supplier_state_code",
    "subtotal",
    "cgst_total",
    "sgst_total",
    "igst_total",
    "tax_total",
    "grand_total",
)


def _media_type_for_path(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".pdf":
        return "application/pdf"
    if ext == ".png":
        return "image/png"
    if ext in (".jpg", ".jpeg"):
        return "image/jpeg"
    return "application/octet-stream"


# --- Suppliers ---


@router.get("/suppliers", response_model=PaginatedResponse[SupplierOut])
def list_suppliers(
    include_inactive: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaginatedResponse[SupplierOut]:
    """List suppliers for the authenticated user's shop."""
    stmt = repo.select_suppliers()
    count_stmt = (
        select(func.count()).select_from(SupplierRow).where(SupplierRow.shop_id == repo.shop_id)
    )
    if not include_inactive:
        stmt = stmt.where(SupplierRow.is_active.is_(True))
        count_stmt = count_stmt.where(SupplierRow.is_active.is_(True))
    total = repo.session.scalar(count_stmt) or 0
    rows = repo.session.scalars(
        stmt.order_by(SupplierRow.supplier_id).limit(limit).offset(offset)
    ).all()
    return PaginatedResponse(
        items=[SupplierOut.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.post("/suppliers", response_model=SupplierOut, status_code=201)
def create_supplier(
    payload: SupplierCreateIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> SupplierOut:
    """Create a supplier in the authenticated user's shop after validating GSTIN checksum."""
    gstin = payload.gstin.strip().upper()
    ok, reason = is_valid_gstin(gstin)
    if not ok:
        raise APIError(422, "invalid_gstin", f"Invalid GSTIN: {reason}")

    sup_id = f"SUP-{repo.shop_id}-{uuid.uuid4().hex[:8].upper()}"
    row = SupplierRow(
        supplier_id=sup_id,
        shop_id=repo.shop_id,
        name=payload.name.strip(),
        gstin=gstin,
        state_code=payload.state_code.strip(),
        state_name=payload.state_name.strip(),
        credit_days=payload.credit_days,
        address=payload.address.strip(),
        layout_id=1,
        is_active=True,
    )
    repo.session.add(row)
    try:
        repo.session.flush()
    except IntegrityError as exc:
        repo.session.rollback()
        raise APIError(
            409, "duplicate_gstin", f"A supplier with GSTIN '{gstin}' already exists in this shop."
        ) from exc

    repo.audit(user.id, "supplier_created", {"supplier_id": sup_id, "gstin": gstin})
    repo.session.commit()
    repo.session.refresh(row)
    return SupplierOut.model_validate(row)


@router.put("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: str,
    payload: SupplierUpdateIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> SupplierOut:
    """Edit an existing supplier belonging to the authenticated user's shop."""
    row = repo.get_supplier_or_404(supplier_id)
    changes: dict[str, object] = {}

    if payload.gstin is not None:
        gstin = payload.gstin.strip().upper()
        ok, reason = is_valid_gstin(gstin)
        if not ok:
            raise APIError(422, "invalid_gstin", f"Invalid GSTIN: {reason}")
        row.gstin = gstin
        changes["gstin"] = gstin
    if payload.name is not None:
        row.name = payload.name.strip()
        changes["name"] = row.name
    if payload.state_code is not None:
        row.state_code = payload.state_code.strip()
        changes["state_code"] = row.state_code
    if payload.state_name is not None:
        row.state_name = payload.state_name.strip()
        changes["state_name"] = row.state_name
    if payload.credit_days is not None:
        row.credit_days = payload.credit_days
        changes["credit_days"] = row.credit_days
    if payload.address is not None:
        row.address = payload.address.strip()
        changes["address"] = row.address

    try:
        repo.session.flush()
    except IntegrityError as exc:
        repo.session.rollback()
        raise APIError(409, "duplicate_gstin", "Another supplier in this shop uses that GSTIN.") from exc

    repo.audit(user.id, "supplier_updated", {"supplier_id": supplier_id, "changes": changes})
    repo.session.commit()
    repo.session.refresh(row)
    return SupplierOut.model_validate(row)


@router.post("/suppliers/{supplier_id}/deactivate", response_model=SupplierOut)
def deactivate_supplier(
    supplier_id: str,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> SupplierOut:
    """Soft-deactivate a supplier belonging to the authenticated user's shop."""
    row = repo.get_supplier_or_404(supplier_id)
    row.is_active = False
    repo.audit(user.id, "supplier_deactivated", {"supplier_id": supplier_id})
    repo.session.commit()
    repo.session.refresh(row)
    return SupplierOut.model_validate(row)


# --- Bills ---


@router.get("/bills", response_model=PaginatedResponse[BillSummaryOut])
def list_bills(
    supplier_id: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaginatedResponse[BillSummaryOut]:
    """List bills for the authenticated user's shop."""
    stmt = repo.select_bills()
    count_stmt = select(func.count()).select_from(BillRow).where(BillRow.shop_id == repo.shop_id)

    if supplier_id is not None:
        stmt = stmt.where(BillRow.supplier_id == supplier_id)
        count_stmt = count_stmt.where(BillRow.supplier_id == supplier_id)
    if date_from is not None:
        stmt = stmt.where(BillRow.bill_date >= date_from)
        count_stmt = count_stmt.where(BillRow.bill_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(BillRow.bill_date <= date_to)
        count_stmt = count_stmt.where(BillRow.bill_date <= date_to)

    total = repo.session.scalar(count_stmt) or 0
    rows = repo.session.scalars(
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
def get_bill(
    bill_id: str,
    repo: TenantRepository = Depends(get_tenant_repo),
) -> BillDetailOut:
    """Return a single bill belonging to the authenticated user's shop (404 otherwise)."""
    row = repo.get_bill_or_404(bill_id)
    return BillDetailOut.model_validate(row)


@router.get("/bills/{bill_id}/file")
def get_bill_file(
    bill_id: str,
    repo: TenantRepository = Depends(get_tenant_repo),
    storage: FileStorage = Depends(get_file_storage),
) -> FileResponse:
    """Serve the uploaded bill file ONLY to users of the owning shop (404 for other shops)."""
    bill = repo.get_bill_or_404(bill_id)
    if not bill.source_file:
        raise APIError(404, "file_not_found", "No file is attached to this bill.")

    src = bill.source_file
    if src.startswith("uploads/"):
        expected_prefix = f"uploads/{repo.shop_id}/"
        if not src.startswith(expected_prefix):
            raise APIError(404, "file_not_found", "Bill file not found for this shop.")
        try:
            path = storage.resolve(src)
        except ValueError as exc:
            raise APIError(404, "file_not_found", "Invalid bill file path.") from exc
    else:
        # Demo shop bills located in data_gen/output/bills/<filename>
        shop = repo.get_shop()
        if not shop.is_demo:
            raise APIError(404, "file_not_found", "Bill file not found.")
        demo_bills_dir = (get_settings().data_dir / "bills").resolve()
        path = (demo_bills_dir / Path(src).name).resolve()
        if demo_bills_dir not in path.parents:
            raise APIError(404, "file_not_found", "Invalid bill file path.")

    if not path.exists() or not path.is_file():
        raise APIError(404, "file_not_found", "Bill file does not exist on disk.")
    return FileResponse(path=str(path), media_type=_media_type_for_path(path))


@router.put("/bills/{bill_id}", response_model=BillEditOut)
def edit_bill(
    bill_id: str,
    payload: BillUpdateIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> BillEditOut:
    """Edit extracted fields on a bill, preserve original extracted values, audit, and re-run validators."""
    bill = repo.get_bill_or_404(bill_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise APIError(400, "no_changes", "No fields were provided to update.")

    if bill.original_extracted is None:
        bill.original_extracted = {
            f: (
                getattr(bill, f).isoformat()
                if isinstance(getattr(bill, f), date)
                else getattr(bill, f)
            )
            for f in EDITABLE_BILL_FIELDS
        }

    now = datetime.now(timezone.utc)
    history = list(bill.edit_history or [])
    changed_fields: list[str] = []

    for field, new_val in updates.items():
        if field not in EDITABLE_BILL_FIELDS:
            continue
        old_val = getattr(bill, field)
        if old_val != new_val:
            setattr(bill, field, new_val)
            changed_fields.append(field)
            history.append(
                {
                    "field": field,
                    "old_value": old_val.isoformat() if isinstance(old_val, date) else old_val,
                    "new_value": new_val.isoformat() if isinstance(new_val, date) else new_val,
                    "edited_by_user_id": user.id,
                    "edited_at": now.isoformat(),
                }
            )

    bill.edit_history = history
    bill.edited_by_user_id = user.id
    bill.edited_at = now
    bill.possibly_misread = is_possibly_misread(bill.supplier_gstin, bill.confidences or {})

    repo.audit(user.id, "bill_edited", {"bill_id": bill_id, "fields": changed_fields})
    repo.session.commit()
    inv = run_investigation(repo)
    repo.session.refresh(bill)
    return BillEditOut(
        bill=BillDetailOut.model_validate(bill),
        investigation=InvestigateOut.model_validate(inv),
    )


# --- Ledger Entries ---


@router.get("/ledger-entries", response_model=PaginatedResponse[LedgerEntryOut])
def list_ledger_entries(
    supplier_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaginatedResponse[LedgerEntryOut]:
    stmt = repo.select_ledger_entries()
    count_stmt = (
        select(func.count())
        .select_from(LedgerEntryRow)
        .where(LedgerEntryRow.shop_id == repo.shop_id)
    )
    if supplier_id:
        stmt = stmt.where(LedgerEntryRow.supplier_id == supplier_id)
        count_stmt = count_stmt.where(LedgerEntryRow.supplier_id == supplier_id)
    total = repo.session.scalar(count_stmt) or 0
    rows = repo.session.scalars(
        stmt.order_by(LedgerEntryRow.entry_date.desc(), LedgerEntryRow.ledger_id)
        .limit(limit)
        .offset(offset)
    ).all()
    return PaginatedResponse(
        items=[LedgerEntryOut.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.post("/ledger-entries", response_model=LedgerEntryOut, status_code=201)
def create_ledger_entry(
    payload: LedgerEntryCreateIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> LedgerEntryOut:
    # Verify supplier belongs to user's shop (404 if not)
    repo.get_supplier_or_404(payload.supplier_id)
    if payload.bill_id:
        repo.get_bill_or_404(payload.bill_id)

    ledger_id = f"LED-{repo.shop_id}-{uuid.uuid4().hex[:8].upper()}"
    row = LedgerEntryRow(
        ledger_id=ledger_id,
        shop_id=repo.shop_id,
        bill_id=payload.bill_id,
        invoice_number=payload.invoice_number.strip(),
        supplier_id=payload.supplier_id,
        entry_date=payload.entry_date,
        due_date=payload.due_date,
        amount=round(payload.amount, 2),
        paid_amount=round(payload.paid_amount, 2),
        status=payload.status,
    )
    repo.session.add(row)
    repo.audit(user.id, "ledger_entry_created", {"ledger_id": ledger_id})
    repo.session.commit()
    repo.session.refresh(row)
    return LedgerEntryOut.model_validate(row)


@router.put("/ledger-entries/{ledger_id}", response_model=LedgerEntryOut)
def update_ledger_entry(
    ledger_id: str,
    payload: LedgerEntryUpdateIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> LedgerEntryOut:
    row = repo.get_ledger_entry_or_404(ledger_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("bill_id"):
        repo.get_bill_or_404(str(updates["bill_id"]))
    for k, v in updates.items():
        setattr(row, k, v.strip() if isinstance(v, str) else v)
    repo.audit(user.id, "ledger_entry_updated", {"ledger_id": ledger_id, "fields": sorted(updates)})
    repo.session.commit()
    repo.session.refresh(row)
    return LedgerEntryOut.model_validate(row)


@router.delete("/ledger-entries/{ledger_id}")
def delete_ledger_entry(
    ledger_id: str,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> dict[str, str]:
    row = repo.get_ledger_entry_or_404(ledger_id)
    repo.session.delete(row)
    repo.audit(user.id, "ledger_entry_deleted", {"ledger_id": ledger_id})
    repo.session.commit()
    return {"status": "deleted", "ledger_id": ledger_id}


# --- Payments ---


@router.get("/payments", response_model=PaginatedResponse[PaymentOut])
def list_payments(
    supplier_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaginatedResponse[PaymentOut]:
    stmt = repo.select_payments()
    count_stmt = (
        select(func.count()).select_from(PaymentRow).where(PaymentRow.shop_id == repo.shop_id)
    )
    if supplier_id:
        stmt = stmt.where(PaymentRow.supplier_id == supplier_id)
        count_stmt = count_stmt.where(PaymentRow.supplier_id == supplier_id)
    total = repo.session.scalar(count_stmt) or 0
    rows = repo.session.scalars(
        stmt.order_by(PaymentRow.payment_date.desc(), PaymentRow.payment_id)
        .limit(limit)
        .offset(offset)
    ).all()
    return PaginatedResponse(
        items=[PaymentOut.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.post("/payments", response_model=PaymentOut, status_code=201)
def create_payment(
    payload: PaymentCreateIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaymentOut:
    repo.get_supplier_or_404(payload.supplier_id)
    if payload.bill_id.strip():
        repo.get_bill_or_404(payload.bill_id.strip())

    payment_id = f"PAY-{repo.shop_id}-{uuid.uuid4().hex[:8].upper()}"
    row = PaymentRow(
        payment_id=payment_id,
        shop_id=repo.shop_id,
        bill_id=payload.bill_id.strip(),
        supplier_id=payload.supplier_id,
        payment_date=payload.payment_date,
        amount=round(payload.amount, 2),
        mode=payload.mode,
        reference=payload.reference.strip(),
    )
    repo.session.add(row)
    repo.audit(user.id, "payment_created", {"payment_id": payment_id, "amount": row.amount})
    repo.session.commit()
    repo.session.refresh(row)
    return PaymentOut.model_validate(row)


@router.put("/payments/{payment_id}", response_model=PaymentOut)
def update_payment(
    payment_id: str,
    payload: PaymentUpdateIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaymentOut:
    row = repo.get_payment_or_404(payment_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("bill_id"):
        repo.get_bill_or_404(str(updates["bill_id"]).strip())
    for k, v in updates.items():
        setattr(row, k, v.strip() if isinstance(v, str) else v)
    repo.audit(user.id, "payment_updated", {"payment_id": payment_id, "fields": sorted(updates)})
    repo.session.commit()
    repo.session.refresh(row)
    return PaymentOut.model_validate(row)


@router.delete("/payments/{payment_id}")
def delete_payment(
    payment_id: str,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> dict[str, str]:
    row = repo.get_payment_or_404(payment_id)
    repo.session.delete(row)
    repo.audit(user.id, "payment_deleted", {"payment_id": payment_id})
    repo.session.commit()
    return {"status": "deleted", "payment_id": payment_id}


# --- GSTR-2B ---


@router.get("/gstr2b-entries", response_model=PaginatedResponse[GSTR2BEntryOut])
def list_gstr2b_entries(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaginatedResponse[GSTR2BEntryOut]:
    total = (
        repo.session.scalar(
            select(func.count())
            .select_from(GSTR2BEntryRow)
            .where(GSTR2BEntryRow.shop_id == repo.shop_id)
        )
        or 0
    )
    rows = repo.session.scalars(
        repo.select_gstr2b_entries()
        .order_by(GSTR2BEntryRow.invoice_date.desc(), GSTR2BEntryRow.gstr2b_id)
        .limit(limit)
        .offset(offset)
    ).all()
    return PaginatedResponse(
        items=[GSTR2BEntryOut.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


# --- Balances & Due This Week ---


@router.get("/balances", response_model=PaginatedResponse[SupplierBalanceOut])
def list_balances(
    supplier_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaginatedResponse[SupplierBalanceOut]:
    """Return supplier balances for the authenticated user's shop."""
    cfg = repo.validator_config()
    inputs = repo.load_validation_inputs()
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
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaginatedResponse[DueThisWeekOut]:
    """Return unpaid/partial bills due within window_days of the shop's as_of_date."""
    cfg = repo.validator_config()
    inputs = repo.load_validation_inputs()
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
