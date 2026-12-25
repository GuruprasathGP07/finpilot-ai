"""Health, metadata, and overview summary endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.auth.deps import require_active_user
from api.auth.security import ensure_default_shop, extract_first_name
from api.db.adapters import load_validation_inputs_from_db
from api.db.models import FindingRow, ShopRow, UserRow
from api.db.session import check_db_connection, get_db
from api.errors import APIError
from api.schemas import HealthOut, MetaOut, OverviewOut
from api.settings import get_settings
from validators.models import ValidatorConfig
from validators.queries import get_due_this_week, get_supplier_balances

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthOut)
def health_check(db: Session = Depends(get_db)) -> HealthOut:
    """Report API and database connectivity status (public)."""
    try:
        ok = check_db_connection(db)
    except Exception as exc:
        raise APIError(
            503, "db_unavailable", f"Database health check failed: {type(exc).__name__}"
        ) from exc
    return HealthOut(status="ok", db=ok)


@router.get("/meta", response_model=MetaOut)
def get_meta(
    user: UserRow = Depends(require_active_user),
    db: Session = Depends(get_db),
) -> MetaOut:
    """Return shop metadata, user first name, timezone, server time, and fixed as_of_date."""
    settings = get_settings()
    shop = db.get(ShopRow, user.shop_id) or ensure_default_shop(db)
    return MetaOut(
        shop_name=shop.name,
        shop_state_code=shop.state_code,
        as_of_date=settings.as_of_date,
        data_source=settings.data_source,
        first_name=extract_first_name(user.full_name),
        timezone=shop.timezone,
        server_time=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/overview", response_model=OverviewOut)
def get_overview(
    _user: UserRow = Depends(require_active_user),
    db: Session = Depends(get_db),
) -> OverviewOut:
    """Return home-screen summary numbers computed strictly via existing validator queries."""
    cfg = ValidatorConfig()
    inputs = load_validation_inputs_from_db(db)

    balances = get_supplier_balances(
        bills=inputs["bills"],
        ledger_entries=inputs["ledger_entries"],
        payments=inputs["payments"],
        suppliers=inputs["suppliers"],
        amount_tolerance=cfg.amount_tolerance,
    )
    due_week = get_due_this_week(
        bills=inputs["bills"],
        ledger_entries=inputs["ledger_entries"],
        payments=inputs["payments"],
        suppliers=inputs["suppliers"],
        as_of_date=cfg.as_of_date,
        window_days=7,
        amount_tolerance=cfg.amount_tolerance,
    )

    outstanding = round(sum(float(b["outstanding_balance"]) for b in balances), 2)
    due_amount = round(sum(float(d["remaining_due"]) for d in due_week), 2)
    due_suppliers = len({d["supplier_id"] or d["supplier_name"] for d in due_week})

    overdue_rows = db.scalars(
        select(FindingRow).where(FindingRow.error_type == "overdue_unpaid_bill")
    ).all()
    overdue_amount = 0.0
    for row in overdue_rows:
        vc = (row.evidence or {}).get("values_compared") or {}
        gt = float(vc.get("grand_total") or 0.0)
        paid = float(vc.get("paid_amount") or 0.0)
        overdue_amount += max(0.0, gt - paid)

    open_findings_count = (
        db.scalar(
            select(func.count())
            .select_from(FindingRow)
            .where(FindingRow.status == "open")
        )
        or 0
    )

    return OverviewOut(
        outstanding=outstanding,
        due_this_week_amount=due_amount,
        due_this_week_suppliers=due_suppliers,
        overdue_amount=round(overdue_amount, 2),
        overdue_count=len(overdue_rows),
        open_findings_count=int(open_findings_count),
        findings_awaiting_decision=int(open_findings_count),
        as_of_date=cfg.as_of_date.isoformat(),
    )
