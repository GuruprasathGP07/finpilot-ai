"""Argon2id hashing, HS256 JWT tokens, refresh rotation, trusted-proxy IP, and rate limiting."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import os
import secrets
import socket
import string
from typing import Any

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Request, Response
import jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db.models import AuditLogRow, LoginAttemptRow, RefreshTokenRow, ShopRow, UserRow
from api.settings import Settings, get_settings

REFRESH_COOKIE_NAME = "finpilot_refresh"
REFRESH_COOKIE_PATH = "/auth"
MIN_JWT_SECRET_LEN = 32
MIN_PASSWORD_LEN = 10
TEMP_PASSWORD_LEN = 14
RATE_LIMIT_MAX_FAILURES = 5
RATE_LIMIT_WINDOW_MINUTES = 15

_PASSWORD_HASHER = PasswordHasher(type=Type.ID)
# Precomputed valid Argon2id hash for constant-time dummy verification on unknown email
_DUMMY_HASH = _PASSWORD_HASHER.hash("finpilot-dummy-constant-time-sentinel")
_TEST_FALLBACK_SECRET = "finpilot-test-only-secret-do-not-use-in-prod-32chars"


def is_test_environment() -> bool:
    """Return True when running inside pytest or explicit TESTING=1 mode."""
    return bool(os.getenv("PYTEST_CURRENT_TEST") or os.getenv("TESTING") == "1")


def get_jwt_secret(settings: Settings | None = None) -> str:
    """Return the validated HS256 secret (refuses weak/missing secret outside tests)."""
    cfg = settings or get_settings()
    secret = cfg.jwt_secret or os.getenv("JWT_SECRET", "")
    if len(secret) >= MIN_JWT_SECRET_LEN:
        return secret
    if is_test_environment():
        return _TEST_FALLBACK_SECRET
    raise RuntimeError(
        f"JWT_SECRET must be set in environment/.env and be at least {MIN_JWT_SECRET_LEN} characters long."
    )


def validate_jwt_secret_on_startup(settings: Settings | None = None) -> None:
    """Enforce JWT_SECRET presence and length at API startup outside tests."""
    get_jwt_secret(settings)


def normalize_email(email: str) -> str:
    """Normalize email to trimmed lowercase."""
    return email.strip().lower()


def hash_password(password: str) -> str:
    """Hash a password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against an Argon2id hash."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_password_constant_time(password: str, password_hash: str | None) -> bool:
    """Always run Argon2id verification even when user does not exist."""
    target = password_hash if password_hash else _DUMMY_HASH
    ok = verify_password(password, target)
    return bool(password_hash and ok)


def validate_new_password(password: str) -> str | None:
    """Return an error message if password does not meet policy, else None."""
    if len(password) < MIN_PASSWORD_LEN:
        return f"Password must be at least {MIN_PASSWORD_LEN} characters long."
    return None


def generate_temp_password(length: int = TEMP_PASSWORD_LEN) -> str:
    """Generate a cryptographically random 14-character temporary password."""
    upper = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    lower = "abcdefghijkmnopqrstuvwxyz"
    digits = "23456789"
    symbols = "!@#$%&*-_"
    alphabet = upper + lower + digits + symbols
    chars = [
        secrets.choice(upper),
        secrets.choice(lower),
        secrets.choice(digits),
        secrets.choice(symbols),
    ]
    chars.extend(secrets.choice(alphabet) for _ in range(max(0, length - len(chars))))
    # Fisher-Yates shuffle with secrets.randbelow
    for i in range(len(chars) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        chars[i], chars[j] = chars[j], chars[i]
    return "".join(chars)


def hash_refresh_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of a raw refresh token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equal(a: str, b: str) -> bool:
    """Constant-time string comparison."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def create_access_token(
    user: UserRow,
    settings: Settings | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Create an HS256 JWT access token (default 15 minutes)."""
    cfg = settings or get_settings()
    secret = get_jwt_secret(cfg)
    now = datetime.now(timezone.utc)
    exp = now + (expires_delta or timedelta(minutes=cfg.access_token_expire_minutes))
    payload: dict[str, Any] = {
        "sub": str(user.id),
        "role": user.role,
        "shop_id": user.shop_id,
        "mcp": bool(user.must_change_password),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=cfg.jwt_algorithm)


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """Decode and validate an HS256 JWT access token."""
    cfg = settings or get_settings()
    secret = get_jwt_secret(cfg)
    payload = jwt.decode(
        token,
        secret,
        algorithms=[cfg.jwt_algorithm],
        options={"require": ["sub", "exp", "iat", "type"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type.")
    return payload


def issue_refresh_token(
    session: Session,
    user_id: int,
    settings: Settings | None = None,
) -> str:
    """Generate a 256-bit refresh token, persist only its SHA-256 hash, and return raw token."""
    cfg = settings or get_settings()
    raw = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    row = RefreshTokenRow(
        user_id=user_id,
        token_hash=hash_refresh_token(raw),
        expires_at=now + timedelta(days=cfg.refresh_token_expire_days),
        revoked_at=None,
    )
    session.add(row)
    return raw


def revoke_all_user_refresh_tokens(session: Session, user_id: int) -> int:
    """Revoke every active refresh token belonging to user_id."""
    now = datetime.now(timezone.utc)
    rows = session.scalars(
        select(RefreshTokenRow).where(
            RefreshTokenRow.user_id == user_id,
            RefreshTokenRow.revoked_at.is_(None),
        )
    ).all()
    for r in rows:
        r.revoked_at = now
    return len(rows)


def _is_localhost_request(request: Request) -> bool:
    host = (request.url.hostname or "").lower()
    if host in ("localhost", "127.0.0.1", "testserver", "::1"):
        return True
    fwd_host = (request.headers.get("host") or "").split(":")[0].lower()
    return fwd_host in ("localhost", "127.0.0.1", "testserver")


def set_refresh_cookie(
    response: Response,
    request: Request,
    raw_token: str,
    settings: Settings | None = None,
) -> None:
    """Set HttpOnly, SameSite=Lax refresh cookie scoped to /auth (Secure off localhost)."""
    cfg = settings or get_settings()
    max_age = cfg.refresh_token_expire_days * 24 * 60 * 60
    secure = not _is_localhost_request(request)
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=secure,
        path=REFRESH_COOKIE_PATH,
        max_age=max_age,
    )


def clear_refresh_cookie(response: Response, request: Request) -> None:
    """Delete the refresh cookie on logout or token revocation."""
    secure = not _is_localhost_request(request)
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=secure,
    )


def _is_trusted_proxy(direct_ip: str, trusted_hosts: list[str]) -> bool:
    if not direct_ip or not trusted_hosts:
        return False
    try:
        client_addr = ipaddress.ip_address(direct_ip)
    except ValueError:
        client_addr = None

    for entry in trusted_hosts:
        if entry == direct_ip:
            return True
        if client_addr is not None:
            try:
                if "/" in entry:
                    if client_addr in ipaddress.ip_network(entry, strict=False):
                        return True
                    continue
                if client_addr == ipaddress.ip_address(entry):
                    return True
                continue
            except ValueError:
                pass
        # Resolve container hostname (e.g. "web" in Docker Compose)
        try:
            infos = socket.getaddrinfo(entry, None)
            resolved_ips = {info[4][0] for info in infos}
            if direct_ip in resolved_ips:
                return True
        except OSError:
            continue
    return False


def get_client_ip(request: Request, trusted_proxy_hosts: list[str] | None = None) -> str:
    """Extract client IP, trusting X-Forwarded-For ONLY when request comes from a trusted proxy."""
    direct_ip = request.client.host if request.client and request.client.host else "unknown"
    trusted = (
        trusted_proxy_hosts
        if trusted_proxy_hosts is not None
        else get_settings().trusted_proxy_hosts
    )
    if _is_trusted_proxy(direct_ip, trusted):
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            first_ip = xff.split(",")[0].strip()
            if first_ip:
                return first_ip
    return direct_ip


def is_login_rate_limited(session: Session, email: str, ip: str) -> bool:
    """Return True if email OR ip has >= 5 failed logins within the last 15 minutes."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=RATE_LIMIT_WINDOW_MINUTES)
    email_fails = (
        session.scalar(
            select(func.count())
            .select_from(LoginAttemptRow)
            .where(
                LoginAttemptRow.email == email,
                LoginAttemptRow.success.is_(False),
                LoginAttemptRow.created_at >= cutoff,
            )
        )
        or 0
    )
    if email_fails >= RATE_LIMIT_MAX_FAILURES:
        return True

    ip_fails = (
        session.scalar(
            select(func.count())
            .select_from(LoginAttemptRow)
            .where(
                LoginAttemptRow.ip == ip,
                LoginAttemptRow.success.is_(False),
                LoginAttemptRow.created_at >= cutoff,
            )
        )
        or 0
    )
    return ip_fails >= RATE_LIMIT_MAX_FAILURES


def record_login_attempt(session: Session, email: str, ip: str, success: bool) -> None:
    """Persist a login attempt for rate-limiting."""
    session.add(LoginAttemptRow(email=email, ip=ip, success=success))


def record_audit_event(
    session: Session,
    user_id: int | None,
    action: str,
    shop_id: int | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Record a security-relevant event in audit_log (never stores passwords or tokens)."""
    session.add(
        AuditLogRow(shop_id=shop_id, user_id=user_id, action=action, details=details)
    )


def ensure_default_shop(session: Session) -> ShopRow:
    """Ensure the single demo shop row exists and return it."""
    shop = session.scalar(select(ShopRow).where(ShopRow.is_demo.is_(True)).order_by(ShopRow.id))
    if shop is None:
        shop = session.scalar(select(ShopRow).order_by(ShopRow.id))
    if shop is not None:
        return shop
    settings = get_settings()
    shop = ShopRow(
        name=settings.shop_name,
        state_code=settings.shop_state_code,
        timezone=settings.shop_timezone,
        is_demo=True,
    )
    session.add(shop)
    session.commit()
    session.refresh(shop)
    return shop


def extract_first_name(full_name: str) -> str:
    """Return the user's first name for greetings."""
    parts = (full_name or "").strip().split()
    return parts[0] if parts else "Owner"
