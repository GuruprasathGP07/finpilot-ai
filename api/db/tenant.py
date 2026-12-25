"""Shared tenant-scoped repository enforcing shop_id isolation across every query."""

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import Depends
from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from api.auth.deps import require_active_user
from api.db.adapters import load_validation_inputs_from_db
from api.db.models import (
    AgentRunRow,
    AuditLogRow,
    BillRow,
    FindingRow,
    GSTR2BEntryRow,
    LedgerEntryRow,
    PaymentRow,
    ShopRow,
    SupplierRow,
    UserRow,
)
from api.db.session import get_db
from api.errors import APIError
from data_gen.config import AS_OF_DATE
from validators.models import ValidatorConfig


class TenantRepository:
    """Single source of truth for shop-scoped database reads, writes, and audit logs.

    shop_id is ALWAYS derived from the authenticated user, never from request parameters.
    Any lookup of another shop's record returns 404 (never 403).
    """

    def __init__(self, session: Session, shop_id: int) -> None:
        self.session = session
        self.shop_id = shop_id

    def get_shop(self) -> ShopRow:
        shop = self.session.get(ShopRow, self.shop_id)
        if shop is None:
            raise APIError(404, "shop_not_found", "Shop not found.")
        return shop

    def validator_config(self) -> ValidatorConfig:
        """Build per-shop ValidatorConfig: demo keeps fixed AS_OF_DATE, real shops use today in shop TZ."""
        shop = self.get_shop()
        if shop.is_demo:
            as_of = AS_OF_DATE
        else:
            try:
                tz = ZoneInfo(shop.timezone)
            except Exception:
                tz = ZoneInfo("Asia/Kolkata")
            as_of = datetime.now(tz).date()
        return ValidatorConfig(shop_state_code=shop.state_code, as_of_date=as_of)

    def load_validation_inputs(self) -> dict[str, Any]:
        return load_validation_inputs_from_db(self.session, shop_id=self.shop_id)

    # Suppliers
    def select_suppliers(self) -> Select[tuple[SupplierRow]]:
        return select(SupplierRow).where(SupplierRow.shop_id == self.shop_id)

    def get_supplier_or_404(self, supplier_id: str) -> SupplierRow:
        row = self.session.scalar(
            self.select_suppliers().where(SupplierRow.supplier_id == supplier_id)
        )
        if row is None:
            raise APIError(404, "supplier_not_found", f"Supplier '{supplier_id}' was not found.")
        return row

    # Bills
    def select_bills(self) -> Select[tuple[BillRow]]:
        return select(BillRow).where(BillRow.shop_id == self.shop_id)

    def get_bill_or_404(self, bill_id: str) -> BillRow:
        row = self.session.scalar(
            self.select_bills()
            .options(selectinload(BillRow.items))
            .where(BillRow.bill_id == bill_id)
        )
        if row is None:
            raise APIError(404, "bill_not_found", f"Bill '{bill_id}' was not found.")
        return row

    # Ledger entries
    def select_ledger_entries(self) -> Select[tuple[LedgerEntryRow]]:
        return select(LedgerEntryRow).where(LedgerEntryRow.shop_id == self.shop_id)

    def get_ledger_entry_or_404(self, ledger_id: str) -> LedgerEntryRow:
        row = self.session.scalar(
            self.select_ledger_entries().where(LedgerEntryRow.ledger_id == ledger_id)
        )
        if row is None:
            raise APIError(
                404, "ledger_entry_not_found", f"Ledger entry '{ledger_id}' was not found."
            )
        return row

    # Payments
    def select_payments(self) -> Select[tuple[PaymentRow]]:
        return select(PaymentRow).where(PaymentRow.shop_id == self.shop_id)

    def get_payment_or_404(self, payment_id: str) -> PaymentRow:
        row = self.session.scalar(
            self.select_payments().where(PaymentRow.payment_id == payment_id)
        )
        if row is None:
            raise APIError(404, "payment_not_found", f"Payment '{payment_id}' was not found.")
        return row

    # GSTR-2B entries
    def select_gstr2b_entries(self) -> Select[tuple[GSTR2BEntryRow]]:
        return select(GSTR2BEntryRow).where(GSTR2BEntryRow.shop_id == self.shop_id)

    # Findings
    def select_findings(self) -> Select[tuple[FindingRow]]:
        return select(FindingRow).where(FindingRow.shop_id == self.shop_id)

    def get_finding_or_404(self, finding_id: int) -> FindingRow:
        row = self.session.scalar(
            self.select_findings().where(FindingRow.id == finding_id)
        )
        if row is None:
            raise APIError(404, "finding_not_found", f"Finding {finding_id} was not found.")
        return row

    # Agent runs
    def select_agent_runs(self) -> Select[tuple[AgentRunRow]]:
        return select(AgentRunRow).where(AgentRunRow.shop_id == self.shop_id)

    def get_agent_run_or_404(self, thread_id: str) -> AgentRunRow:
        row = self.session.scalar(
            self.select_agent_runs().where(AgentRunRow.thread_id == thread_id)
        )
        if row is None:
            raise APIError(
                404, "thread_not_found", f"Agent run thread '{thread_id}' was not found."
            )
        return row

    # Audit log
    def audit(
        self,
        user_id: int | None,
        action: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.session.add(
            AuditLogRow(
                shop_id=self.shop_id,
                user_id=user_id,
                action=action,
                details=details,
            )
        )


def get_tenant_repo(
    user: UserRow = Depends(require_active_user),
    db: Session = Depends(get_db),
) -> TenantRepository:
    """FastAPI dependency returning a TenantRepository locked to the authenticated user's shop."""
    return TenantRepository(session=db, shop_id=user.shop_id)
