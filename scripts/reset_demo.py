"""Reset and reload demo data for the demo shop ONLY without touching shops, users, or refresh tokens."""

import json
from pathlib import Path
import sys
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api.auth.security import ensure_default_shop
from api.db.models import (
    AgentRunRow,
    BillRow,
    FindingRow,
    GSTR2BEntryRow,
    LedgerEntryRow,
    LineItemRow,
    PaymentRow,
    ShopRow,
    SupplierRow,
)
from api.db.session import get_session_factory
from api.db.tenant import TenantRepository
from api.services.investigate import run_investigation
from api.services.loader import load_demo_data
from api.settings import get_settings


def _reset_with_session(
    session: Session,
    data_dir: Path,
    extracted_bills_path: Path,
) -> dict[str, Any]:
    demo_shop = session.scalar(
        select(ShopRow).where(ShopRow.is_demo.is_(True)).order_by(ShopRow.id)
    )
    if demo_shop is None:
        demo_shop = ensure_default_shop(session)
        demo_shop.is_demo = True
        session.commit()

    sid = demo_shop.id
    # Delete ONLY the demo shop's operational data; NEVER touch shops, users, or refresh_tokens
    session.execute(delete(AgentRunRow).where(AgentRunRow.shop_id == sid))
    session.execute(delete(FindingRow).where(FindingRow.shop_id == sid))
    session.execute(delete(GSTR2BEntryRow).where(GSTR2BEntryRow.shop_id == sid))
    session.execute(delete(PaymentRow).where(PaymentRow.shop_id == sid))
    session.execute(delete(LedgerEntryRow).where(LedgerEntryRow.shop_id == sid))
    session.execute(delete(LineItemRow).where(LineItemRow.shop_id == sid))
    session.execute(delete(BillRow).where(BillRow.shop_id == sid))
    session.execute(delete(SupplierRow).where(SupplierRow.shop_id == sid))
    session.commit()

    loaded = load_demo_data(
        session=session,
        data_dir=data_dir,
        extracted_bills_path=extracted_bills_path,
        shop_id=sid,
    )
    inv = run_investigation(TenantRepository(session, sid))
    return {
        "demo_shop_id": sid,
        "loaded": loaded,
        "findings": inv["total_findings"],
    }


def reset_demo_shop(
    session: Session | None = None,
    data_dir: Path | None = None,
    extracted_bills_path: Path | None = None,
) -> dict[str, Any]:
    """Clear operational rows for the demo shop and reload SEED=42 demo data cleanly."""
    settings = get_settings()
    resolved_data_dir = data_dir or settings.data_dir
    resolved_extracted = extracted_bills_path or settings.extracted_bills_path

    if session is not None:
        return _reset_with_session(session, resolved_data_dir, resolved_extracted)

    session_factory = get_session_factory()
    with session_factory() as own_session:
        return _reset_with_session(own_session, resolved_data_dir, resolved_extracted)


def main() -> None:
    result = reset_demo_shop()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
