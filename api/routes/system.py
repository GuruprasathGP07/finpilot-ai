"""Health and metadata endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.db.session import check_db_connection, get_db
from api.errors import APIError
from api.schemas import HealthOut, MetaOut
from api.settings import get_settings

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthOut)
def health_check(db: Session = Depends(get_db)) -> HealthOut:
    """Report API and database connectivity status."""
    try:
        ok = check_db_connection(db)
    except Exception as exc:
        raise APIError(503, "db_unavailable", f"Database health check failed: {type(exc).__name__}") from exc
    return HealthOut(status="ok", db=ok)


@router.get("/meta", response_model=MetaOut)
def get_meta() -> MetaOut:
    """Return shop metadata and the fixed as_of_date used by validators."""
    settings = get_settings()
    return MetaOut(
        shop_name=settings.shop_name,
        shop_state_code=settings.shop_state_code,
        as_of_date=settings.as_of_date,
        data_source=settings.data_source,
    )
