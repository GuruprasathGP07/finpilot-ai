"""Stage 9 authentication, authorization, refresh rotation, rate limiting, and proxy IP tests."""

from collections.abc import Generator
from datetime import timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session
from starlette.requests import Request

from api.auth.security import (
    REFRESH_COOKIE_NAME,
    create_access_token,
    ensure_default_shop,
    get_client_ip,
    get_jwt_secret,
    hash_password,
    verify_password,
)
from api.db.models import UserRow
from api.db.session import get_db
from api.main import create_app
from api.settings import load_settings


@pytest.fixture()
def anon_client(db_session: Session) -> Generator[TestClient, None, None]:
    """Unauthenticated TestClient bound to finpilot_test."""
    app = create_app()

    def _ov_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _ov_db
    with TestClient(app) as c:
        yield c


def _seed_user(
    db: Session,
    email: str,
    password: str,
    full_name: str,
    role: str = "owner",
    must_change_password: bool = False,
    is_active: bool = True,
) -> UserRow:
    shop = ensure_default_shop(db)
    user = UserRow(
        email=email.lower(),
        password_hash=hash_password(password),
        full_name=full_name,
        role=role,
        shop_id=shop.id,
        must_change_password=must_change_password,
        is_active=is_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_argon2id_hashing_and_jwt_secret_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    pw = "MyShopSecret#2026"
    hashed = hash_password(pw)
    assert hashed.startswith("$argon2id$")
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong-password", hashed) is False

    # Outside test mode, missing or short JWT_SECRET must raise RuntimeError
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setenv("JWT_SECRET", "short-secret")
    settings = load_settings()
    with pytest.raises(RuntimeError, match="at least 32 characters"):
        get_jwt_secret(settings)


def test_unauthenticated_401_and_public_health(anon_client: TestClient) -> None:
    r_health = anon_client.get("/health")
    assert r_health.status_code == 200
    assert r_health.headers["x-content-type-options"] == "nosniff"
    assert r_health.headers["x-frame-options"] == "DENY"

    for path in ("/meta", "/overview", "/bills", "/findings", "/balances", "/runs", "/admin/users"):
        r = anon_client.get(path)
        assert r.status_code == 401, f"Expected 401 on {path}, got {r.status_code}"


def test_login_success_generic_failure_and_rate_limit(
    db_session: Session, anon_client: TestClient
) -> None:
    _seed_user(db_session, "shop@example.com", "CorrectPass123!", "Priya Nair")

    # Wrong password and unknown email must return identical generic message
    r_wrong = anon_client.post(
        "/auth/login", json={"email": "shop@example.com", "password": "wrong"}
    )
    assert r_wrong.status_code == 401
    assert r_wrong.json()["error"]["message"] == "Incorrect email or password"

    r_unknown = anon_client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": "wrong"}
    )
    assert r_unknown.status_code == 401
    assert r_unknown.json()["error"]["message"] == "Incorrect email or password"

    # Trigger 5 total failures from same IP -> 6th returns 429
    for _ in range(3):
        r = anon_client.post(
            "/auth/login", json={"email": "shop@example.com", "password": "bad"}
        )
        assert r.status_code == 401

    r_limited = anon_client.post(
        "/auth/login", json={"email": "shop@example.com", "password": "CorrectPass123!"}
    )
    assert r_limited.status_code == 429
    assert r_limited.json()["error"]["code"] == "rate_limited"


def test_xff_trusted_only_from_nginx_proxy() -> None:
    def _make_request(client_host: str, xff: str | None) -> Request:
        headers = [(b"x-forwarded-for", xff.encode("utf-8"))] if xff else []
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/auth/login",
            "headers": headers,
            "client": (client_host, 12345),
        }
        return Request(scope)

    # Untrusted direct client spoofing X-Forwarded-For -> header MUST be ignored
    req_untrusted = _make_request("203.0.113.50", "198.51.100.9")
    assert get_client_ip(req_untrusted, trusted_proxy_hosts=["172.18.0.5"]) == "203.0.113.50"

    # Request arriving from the trusted nginx proxy IP -> X-Forwarded-For IS used
    req_trusted = _make_request("172.18.0.5", "198.51.100.9, 172.18.0.5")
    assert get_client_ip(req_trusted, trusted_proxy_hosts=["172.18.0.5"]) == "198.51.100.9"


def test_access_token_expiry_refresh_rotation_reuse_detection_and_logout(
    db_session: Session, anon_client: TestClient
) -> None:
    user = _seed_user(db_session, "rot@example.com", "RotatePass123!", "Karthik Rao")

    # Expired access token -> 401
    expired = create_access_token(user, expires_delta=timedelta(seconds=-10))
    r_exp = anon_client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r_exp.status_code == 401

    # Login sets HttpOnly refresh cookie
    r_login = anon_client.post(
        "/auth/login", json={"email": "rot@example.com", "password": "RotatePass123!"}
    )
    assert r_login.status_code == 200
    token1_cookie = anon_client.cookies.get(REFRESH_COOKIE_NAME)
    assert token1_cookie is not None

    # Refresh rotates token1 -> token2
    r_ref1 = anon_client.post("/auth/refresh")
    assert r_ref1.status_code == 200
    token2_cookie = anon_client.cookies.get(REFRESH_COOKIE_NAME)
    assert token2_cookie is not None and token2_cookie != token1_cookie

    # Reusing already-rotated token1 -> 401 AND revokes token2 as well
    r_reuse = anon_client.post(
        "/auth/refresh", cookies={REFRESH_COOKIE_NAME: token1_cookie}
    )
    assert r_reuse.status_code == 401
    assert r_reuse.json()["error"]["code"] == "refresh_token_reused"

    r_after_reuse = anon_client.post(
        "/auth/refresh", cookies={REFRESH_COOKIE_NAME: token2_cookie}
    )
    assert r_after_reuse.status_code == 401

    # Fresh login + logout revokes cookie
    r_login2 = anon_client.post(
        "/auth/login", json={"email": "rot@example.com", "password": "RotatePass123!"}
    )
    assert r_login2.status_code == 200
    access2 = r_login2.json()["access_token"]
    cookie_before_logout = anon_client.cookies.get(REFRESH_COOKIE_NAME)
    assert cookie_before_logout is not None

    r_out = anon_client.post(
        "/auth/logout", headers={"Authorization": f"Bearer {access2}"}
    )
    assert r_out.status_code == 200

    r_ref_after_logout = anon_client.post(
        "/auth/refresh", cookies={REFRESH_COOKIE_NAME: cookie_before_logout}
    )
    assert r_ref_after_logout.status_code == 401


def test_admin_user_lifecycle_forced_password_change_and_disabled_user(
    db_session: Session, anon_client: TestClient
) -> None:
    _seed_user(db_session, "admin@example.com", "AdminPass123!", "Meera Iyer", role="admin")

    # Admin logs in
    r_adm = anon_client.post(
        "/auth/login", json={"email": "admin@example.com", "password": "AdminPass123!"}
    )
    assert r_adm.status_code == 200
    adm_headers = {"Authorization": f"Bearer {r_adm.json()['access_token']}"}

    # Admin creates owner -> 14-char temp password returned once, must_change_password=True
    r_create = anon_client.post(
        "/admin/users",
        headers=adm_headers,
        json={"email": "OwnerNew@Example.com", "full_name": "Vikram Das"},
    )
    assert r_create.status_code == 201
    created = r_create.json()
    temp_pw = created["temporary_password"]
    owner_id = created["user"]["id"]
    assert len(temp_pw) == 14
    assert created["user"]["email"] == "ownernew@example.com"
    assert created["user"]["must_change_password"] is True

    # Owner logs in with temp password
    r_own = anon_client.post(
        "/auth/login", json={"email": "ownernew@example.com", "password": temp_pw}
    )
    assert r_own.status_code == 200
    own_token = r_own.json()["access_token"]
    own_headers = {"Authorization": f"Bearer {own_token}"}

    # While must_change_password=True, /auth/me works, but /meta and /bills return 403
    assert anon_client.get("/auth/me", headers=own_headers).status_code == 200
    r_blocked = anon_client.get("/bills", headers=own_headers)
    assert r_blocked.status_code == 403
    assert r_blocked.json()["error"]["code"] == "password_change_required"

    # Owner changes password -> clears must_change_password
    r_chg = anon_client.post(
        "/auth/change-password",
        headers=own_headers,
        json={"current_password": temp_pw, "new_password": "NewOwnerPassword#99"},
    )
    assert r_chg.status_code == 200
    new_own_token = r_chg.json()["access_token"]
    new_own_headers = {"Authorization": f"Bearer {new_own_token}"}
    assert r_chg.json()["user"]["must_change_password"] is False

    # Now /meta and /overview work, while /admin/users returns 403 for owner
    r_meta = anon_client.get("/meta", headers=new_own_headers)
    assert r_meta.status_code == 200
    assert r_meta.json()["first_name"] == "Vikram"
    assert r_meta.json()["timezone"] == "Asia/Kolkata"
    assert "server_time" in r_meta.json()

    r_ov = anon_client.get("/overview", headers=new_own_headers)
    assert r_ov.status_code == 200
    assert "outstanding" in r_ov.json()
    assert "due_this_week_suppliers" in r_ov.json()

    r_forbid = anon_client.get("/admin/users", headers=new_own_headers)
    assert r_forbid.status_code == 403
    assert r_forbid.json()["error"]["code"] == "admin_required"

    # Admin disables owner -> owner cannot use access token, refresh, or log in
    r_dis = anon_client.post(f"/admin/users/{owner_id}/disable", headers=adm_headers)
    assert r_dis.status_code == 200
    assert r_dis.json()["is_active"] is False

    assert anon_client.get("/bills", headers=new_own_headers).status_code == 401
    assert anon_client.post("/auth/refresh").status_code == 401
    r_dis_login = anon_client.post(
        "/auth/login",
        json={"email": "ownernew@example.com", "password": "NewOwnerPassword#99"},
    )
    assert r_dis_login.status_code == 401
    assert r_dis_login.json()["error"]["message"] == "Incorrect email or password"
