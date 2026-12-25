"""Admin-only user management endpoints (create owner, list, reset password, disable)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.auth.deps import require_admin
from api.auth.security import (
    ensure_default_shop,
    generate_temp_password,
    hash_password,
    normalize_email,
    record_audit_event,
    revoke_all_user_refresh_tokens,
)
from api.db.models import UserRow
from api.db.session import get_db
from api.errors import APIError
from api.schemas import (
    AdminCreateUserIn,
    AdminTempPasswordOut,
    AdminUserOut,
    PaginatedResponse,
)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _to_admin_user_out(u: UserRow) -> AdminUserOut:
    return AdminUserOut(
        id=u.id,
        email=u.email,
        full_name=u.full_name,
        role=u.role,  # type: ignore[arg-type]
        shop_id=u.shop_id,
        must_change_password=u.must_change_password,
        is_active=u.is_active,
        created_at=u.created_at,
        last_login_at=u.last_login_at,
    )


@router.post("/users", response_model=AdminTempPasswordOut, status_code=201)
def create_owner_user(
    payload: AdminCreateUserIn,
    admin: UserRow = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminTempPasswordOut:
    """Create a shop owner account with a generated 14-char temporary password returned once."""
    email = normalize_email(payload.email)
    if "@" not in email or "." not in email.split("@")[-1]:
        raise APIError(422, "invalid_email", "Please provide a valid email address.")

    existing = db.scalar(select(UserRow).where(UserRow.email == email))
    if existing is not None:
        raise APIError(409, "email_exists", f"A user with email '{email}' already exists.")

    shop = ensure_default_shop(db)
    temp_password = generate_temp_password(14)
    new_user = UserRow(
        email=email,
        password_hash=hash_password(temp_password),
        full_name=payload.full_name.strip(),
        role="owner",
        shop_id=shop.id,
        must_change_password=True,
        is_active=True,
    )
    db.add(new_user)
    db.flush()
    record_audit_event(db, admin.id, f"admin_created_user:{new_user.id}")
    db.commit()
    db.refresh(new_user)

    return AdminTempPasswordOut(
        user=_to_admin_user_out(new_user),
        temporary_password=temp_password,
    )


@router.get("/users", response_model=PaginatedResponse[AdminUserOut])
def list_users(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminUserOut]:
    """List all user accounts (admin only)."""
    total = db.scalar(select(func.count()).select_from(UserRow)) or 0
    rows = db.scalars(
        select(UserRow).order_by(UserRow.id).limit(limit).offset(offset)
    ).all()
    return PaginatedResponse(
        items=[_to_admin_user_out(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.post("/users/{user_id}/reset-password", response_model=AdminTempPasswordOut)
def reset_user_password(
    user_id: int,
    admin: UserRow = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminTempPasswordOut:
    """Issue a new 14-char temporary password (returned once), force change, revoke tokens."""
    target = db.get(UserRow, user_id)
    if target is None:
        raise APIError(404, "user_not_found", f"User {user_id} was not found.")

    temp_password = generate_temp_password(14)
    target.password_hash = hash_password(temp_password)
    target.must_change_password = True
    revoke_all_user_refresh_tokens(db, target.id)
    record_audit_event(db, admin.id, f"admin_reset_password:{target.id}")
    db.commit()
    db.refresh(target)

    return AdminTempPasswordOut(
        user=_to_admin_user_out(target),
        temporary_password=temp_password,
    )


@router.post("/users/{user_id}/disable", response_model=AdminUserOut)
def disable_user(
    user_id: int,
    admin: UserRow = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminUserOut:
    """Disable a user account and revoke all of their refresh tokens."""
    target = db.get(UserRow, user_id)
    if target is None:
        raise APIError(404, "user_not_found", f"User {user_id} was not found.")
    if target.id == admin.id:
        raise APIError(400, "cannot_disable_self", "You cannot disable your own admin account.")

    target.is_active = False
    revoke_all_user_refresh_tokens(db, target.id)
    record_audit_event(db, admin.id, f"admin_disabled_user:{target.id}")
    db.commit()
    db.refresh(target)

    return _to_admin_user_out(target)
