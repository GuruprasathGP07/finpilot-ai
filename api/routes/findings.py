"""Shop-scoped findings listing, investigation trigger, and human approve/reject endpoints."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import JSONB

from api.auth.deps import require_active_user
from api.db.models import FindingRow, UserRow
from api.db.tenant import TenantRepository, get_tenant_repo
from api.errors import APIError
from api.schemas import DecisionIn, FindingOut, InvestigateOut, PaginatedResponse
from api.services.investigate import run_investigation

router = APIRouter(tags=["findings"], dependencies=[Depends(require_active_user)])


@router.get("/findings", response_model=PaginatedResponse[FindingOut])
def list_findings(
    error_type: str | None = Query(default=None),
    status: Literal["open", "approved", "rejected"] | None = Query(default=None),
    bill_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaginatedResponse[FindingOut]:
    """List validation findings scoped to the authenticated user's shop."""
    stmt = repo.select_findings()
    count_stmt = (
        select(func.count()).select_from(FindingRow).where(FindingRow.shop_id == repo.shop_id)
    )

    if error_type is not None:
        stmt = stmt.where(FindingRow.error_type == error_type)
        count_stmt = count_stmt.where(FindingRow.error_type == error_type)
    if status is not None:
        stmt = stmt.where(FindingRow.status == status)
        count_stmt = count_stmt.where(FindingRow.status == status)
    if bill_id is not None:
        bill_filter = cast(FindingRow.record_ids, JSONB).contains([bill_id])
        stmt = stmt.where(bill_filter)
        count_stmt = count_stmt.where(bill_filter)

    total = repo.session.scalar(count_stmt) or 0
    rows = repo.session.scalars(
        stmt.order_by(FindingRow.id).limit(limit).offset(offset)
    ).all()
    return PaginatedResponse(
        items=[FindingOut.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get("/findings/{finding_id}", response_model=FindingOut)
def get_finding(
    finding_id: int,
    repo: TenantRepository = Depends(get_tenant_repo),
) -> FindingOut:
    """Return a single validation finding for the user's shop (404 otherwise)."""
    row = repo.get_finding_or_404(finding_id)
    return FindingOut.model_validate(row)


@router.post("/investigate", response_model=InvestigateOut)
def investigate(
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> InvestigateOut:
    """Run all deterministic validators for the user's shop and upsert findings idempotently."""
    result = run_investigation(repo)
    repo.audit(
        user.id,
        "investigate_run",
        {"total_findings": result["total_findings"], "new_findings": result["new_findings"]},
    )
    repo.session.commit()
    return InvestigateOut.model_validate(result)


@router.post("/findings/{finding_id}/decision", response_model=FindingOut)
def decide_finding(
    finding_id: int,
    payload: DecisionIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> FindingOut:
    """Approve or reject an open finding belonging to the user's shop. Deciding twice returns 409."""
    row = repo.get_finding_or_404(finding_id)
    if row.status != "open":
        raise APIError(
            409,
            "already_decided",
            f"Finding {finding_id} has already been {row.status}.",
        )

    row.status = "approved" if payload.decision == "approve" else "rejected"
    row.decided_at = datetime.now(timezone.utc)
    repo.audit(
        user.id,
        f"finding_{row.status}",
        {"finding_id": finding_id, "error_type": row.error_type},
    )
    repo.session.commit()
    repo.session.refresh(row)
    return FindingOut.model_validate(row)
