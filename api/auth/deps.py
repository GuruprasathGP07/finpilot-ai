"""FastAPI authentication and RBAC dependencies."""

from fastapi import Depends, Request
import jwt
from sqlalchemy.orm import Session

from api.auth.security import decode_access_token
from api.db.models import UserRow
from api.db.session import get_db
from api.errors import APIError


def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("authorization") or ""
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise APIError(401, "unauthorized", "Authentication required.")
    return parts[1].strip()


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> UserRow:
    """Validate Bearer access token and return the active UserRow (allows must_change_password)."""
    token = _extract_bearer_token(request)
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise APIError(401, "invalid_token", "Invalid or expired access token.") from exc

    user = db.get(UserRow, user_id)
    if user is None or not user.is_active:
        raise APIError(401, "unauthorized", "Account is inactive or no longer exists.")
    return user


def require_active_user(user: UserRow = Depends(get_current_user)) -> UserRow:
    """Require an active user who has completed any forced password change."""
    if user.must_change_password:
        raise APIError(
            403,
            "password_change_required",
            "You must change your temporary password before accessing this resource.",
        )
    return user


def require_admin(user: UserRow = Depends(require_active_user)) -> UserRow:
    """Require an active admin user (returns 403 for non-admin roles)."""
    if user.role != "admin":
        raise APIError(403, "admin_required", "Administrator privileges are required.")
    return user
