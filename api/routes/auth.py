"""Authentication endpoints: login, refresh (with rotation + reuse detection), logout, me, change-password."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.auth.deps import get_current_user
from api.auth.security import (
    REFRESH_COOKIE_NAME,
    clear_refresh_cookie,
    constant_time_equal,
    create_access_token,
    ensure_default_shop,
    extract_first_name,
    get_client_ip,
    hash_password,
    hash_refresh_token,
    is_login_rate_limited,
    issue_refresh_token,
    normalize_email,
    record_audit_event,
    record_login_attempt,
    revoke_all_user_refresh_tokens,
    set_refresh_cookie,
    validate_new_password,
    verify_password,
    verify_password_constant_time,
)
from api.db.models import RefreshTokenRow, ShopRow, UserRow
from api.db.session import get_db
from api.errors import APIError
from api.schemas import AuthTokenOut, AuthUserOut, ChangePasswordIn, LoginIn
from api.settings import get_settings

router = APIRouter(prefix="/auth", tags=["auth"])

GENERIC_LOGIN_ERROR = "Incorrect email or password"


def _build_auth_user_out(db: Session, user: UserRow) -> AuthUserOut:
    shop = db.get(ShopRow, user.shop_id) or ensure_default_shop(db)
    return AuthUserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        first_name=extract_first_name(user.full_name),
        role=user.role,  # type: ignore[arg-type]
        shop_id=shop.id,
        shop_name=shop.name,
        timezone=shop.timezone,
        must_change_password=user.must_change_password,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
    )


@router.post("/login", response_model=AuthTokenOut)
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenOut:
    """Authenticate user with Argon2id, enforce 5-failure/15m rate limit, and issue tokens."""
    email = normalize_email(payload.email)
    ip = get_client_ip(request)

    if is_login_rate_limited(db, email=email, ip=ip):
        raise APIError(
            429,
            "rate_limited",
            "Too many failed login attempts. Try again in 15 minutes.",
        )

    user = db.scalar(select(UserRow).where(UserRow.email == email))
    password_ok = verify_password_constant_time(
        payload.password, user.password_hash if user is not None else None
    )

    if user is None or not user.is_active or not password_ok:
        record_login_attempt(db, email=email, ip=ip, success=False)
        record_audit_event(db, user.id if user is not None else None, "login_failed")
        db.commit()
        raise APIError(401, "invalid_credentials", GENERIC_LOGIN_ERROR)

    settings = get_settings()
    user.last_login_at = datetime.now(timezone.utc)
    record_login_attempt(db, email=email, ip=ip, success=True)
    record_audit_event(db, user.id, "login_success")

    raw_refresh = issue_refresh_token(db, user.id, settings=settings)
    db.commit()
    db.refresh(user)

    set_refresh_cookie(response, request, raw_refresh, settings=settings)
    access_token = create_access_token(user, settings=settings)
    return AuthTokenOut(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=_build_auth_user_out(db, user),
    )


@router.post("/refresh", response_model=AuthTokenOut)
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenOut:
    """Rotate HttpOnly refresh token; reuse of a revoked token revokes all user tokens."""
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_token:
        raise APIError(401, "missing_refresh_token", "Refresh token missing.")

    token_hash = hash_refresh_token(raw_token)
    token_row = db.scalar(
        select(RefreshTokenRow).where(RefreshTokenRow.token_hash == token_hash)
    )
    if token_row is None or not constant_time_equal(token_row.token_hash, token_hash):
        clear_refresh_cookie(response, request)
        raise APIError(401, "invalid_refresh_token", "Invalid refresh token.")

    now = datetime.now(timezone.utc)

    # Reuse detection: revoked token presented again -> revoke ALL tokens for this user
    if token_row.revoked_at is not None:
        revoke_all_user_refresh_tokens(db, token_row.user_id)
        record_audit_event(db, token_row.user_id, "refresh_token_reuse_detected")
        db.commit()
        clear_refresh_cookie(response, request)
        raise APIError(
            401,
            "refresh_token_reused",
            "Session invalidated due to token reuse. Please sign in again.",
        )

    expires_at = (
        token_row.expires_at
        if token_row.expires_at.tzinfo is not None
        else token_row.expires_at.replace(tzinfo=timezone.utc)
    )
    if expires_at <= now:
        token_row.revoked_at = now
        db.commit()
        clear_refresh_cookie(response, request)
        raise APIError(401, "refresh_token_expired", "Session expired. Please sign in again.")

    user = db.get(UserRow, token_row.user_id)
    if user is None or not user.is_active:
        revoke_all_user_refresh_tokens(db, token_row.user_id)
        db.commit()
        clear_refresh_cookie(response, request)
        raise APIError(401, "unauthorized", "Account is disabled.")

    settings = get_settings()
    token_row.revoked_at = now
    new_raw = issue_refresh_token(db, user.id, settings=settings)
    record_audit_event(db, user.id, "token_refreshed")
    db.commit()

    set_refresh_cookie(response, request, new_raw, settings=settings)
    access_token = create_access_token(user, settings=settings)
    return AuthTokenOut(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=_build_auth_user_out(db, user),
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    user: UserRow = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Revoke current refresh token (and clear cookie)."""
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    now = datetime.now(timezone.utc)
    if raw_token:
        token_hash = hash_refresh_token(raw_token)
        token_row = db.scalar(
            select(RefreshTokenRow).where(RefreshTokenRow.token_hash == token_hash)
        )
        if token_row is not None and token_row.revoked_at is None:
            token_row.revoked_at = now
    record_audit_event(db, user.id, "logout")
    db.commit()
    clear_refresh_cookie(response, request)
    return {"status": "logged_out"}


@router.get("/me", response_model=AuthUserOut)
def get_me(
    user: UserRow = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthUserOut:
    """Return the currently authenticated user profile."""
    return _build_auth_user_out(db, user)


@router.post("/change-password", response_model=AuthTokenOut)
def change_password(
    payload: ChangePasswordIn,
    request: Request,
    response: Response,
    user: UserRow = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthTokenOut:
    """Change current user's password, clear must_change_password, and rotate tokens."""
    if not verify_password(payload.current_password, user.password_hash):
        raise APIError(400, "invalid_current_password", "Current password is incorrect.")

    policy_err = validate_new_password(payload.new_password)
    if policy_err:
        raise APIError(400, "weak_password", policy_err)

    if verify_password(payload.new_password, user.password_hash):
        raise APIError(
            400,
            "password_unchanged",
            "New password must be different from your current password.",
        )

    settings = get_settings()
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    revoke_all_user_refresh_tokens(db, user.id)
    new_raw = issue_refresh_token(db, user.id, settings=settings)
    record_audit_event(db, user.id, "password_changed")
    db.commit()
    db.refresh(user)

    set_refresh_cookie(response, request, new_raw, settings=settings)
    access_token = create_access_token(user, settings=settings)
    return AuthTokenOut(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=_build_auth_user_out(db, user),
    )
