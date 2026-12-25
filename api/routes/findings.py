"""Findings listing, investigation trigger, and human approve/reject endpoints."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from api.auth.deps import require_active_user
from api.db.models import FindingRow
from api.db.session import get_db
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
    db: Session = Depends(get_db),
) -> PaginatedResponse[FindingOut]:
    """List validation findings with optional error_type, status, and bill_id filters."""
    stmt = select(FindingRow)
    count_stmt = select(func.count()).select_from(FindingRow)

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

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(FindingRow.id).limit(limit).offset(offset)
    ).all()
    return PaginatedResponse(
        items=[FindingOut.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get("/findings/{finding_id}", response_model=FindingOut)
def get_finding(finding_id: int, db: Session = Depends(get_db)) -> FindingOut:
    """Return a single validation finding by ID."""
    row = db.get(FindingRow, finding_id)
    if row is None:
        raise APIError(404, "finding_not_found", f"Finding {finding_id} was not found.")
    return FindingOut.model_validate(row)


@router.post("/investigate", response_model=InvestigateOut)
def investigate(db: Session = Depends(get_db)) -> InvestigateOut:
    """Run all deterministic validators on DB data and upsert findings idempotently."""
    result = run_investigation(db)
    return InvestigateOut.model_validate(result)


@router.post("/findings/{finding_id}/decision", response_model=FindingOut)
def decide_finding(
    finding_id: int,
    payload: DecisionIn,
    db: Session = Depends(get_db),
) -> FindingOut:
    """Approve or reject an open finding. Deciding twice returns 409 Conflict."""
    row = db.get(FindingRow, finding_id)
    if row is None:
        raise APIError(404, "finding_not_found", f"Finding {finding_id} was not found.")
    if row.status != "open":
        raise APIError(
            409,
            "already_decided",
            f"Finding {finding_id} has already been {row.status}.",
        )

    row.status = "approved" if payload.decision == "approve" else "rejected"
    row.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return FindingOut.model_validate(row)
