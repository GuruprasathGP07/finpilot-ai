"""Centralized environment-based configuration for the FinPilot API."""

from functools import lru_cache
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

from data_gen.config import AS_OF_DATE, SHOP_NAME, SHOP_STATE_CODE

REPO_ROOT = Path(__file__).resolve().parent.parent


def _resolve_path(raw: str | None, default: Path) -> Path:
    if not raw:
        return default
    p = Path(raw)
    return p if p.is_absolute() else (REPO_ROOT / p)


def _parse_origins(raw: str | None) -> list[str]:
    if not raw:
        return ["http://localhost:5173"]
    return [item.strip() for item in raw.split(",") if item.strip()]


class Settings(BaseModel):
    """Typed application settings loaded from environment variables."""

    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str
    postgres_port: int
    database_url: str
    test_database_url: str
    cors_origins: list[str]
    uploads_dir: Path
    extraction_cache_dir: Path
    data_dir: Path
    extracted_bills_path: Path
    shop_name: str = SHOP_NAME
    shop_state_code: str = SHOP_STATE_CODE
    shop_timezone: str = "Asia/Kolkata"
    as_of_date: str = AS_OF_DATE.isoformat()
    data_source: str = "demo (SEED=42)"
    max_upload_bytes: int = 10 * 1024 * 1024
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    trusted_proxy_hosts: list[str] = []


def load_settings() -> Settings:
    """Read settings from environment (and local .env if present) without logging values."""
    load_dotenv(REPO_ROOT / ".env")
    user = os.getenv("POSTGRES_USER", "finpilot")
    password = os.getenv("POSTGRES_PASSWORD", "finpilot")
    db = os.getenv("POSTGRES_DB", "finpilot")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = int(os.getenv("POSTGRES_PORT", "5432"))

    default_db_url = f"postgresql+psycopg://{user}:{password}@{host}:{port}/{db}"
    default_test_url = f"postgresql+psycopg://{user}:{password}@{host}:{port}/finpilot_test"

    return Settings(
        postgres_user=user,
        postgres_password=password,
        postgres_db=db,
        postgres_host=host,
        postgres_port=port,
        database_url=os.getenv("DATABASE_URL") or default_db_url,
        test_database_url=os.getenv("TEST_DATABASE_URL") or default_test_url,
        cors_origins=_parse_origins(os.getenv("CORS_ORIGINS")),
        uploads_dir=_resolve_path(os.getenv("UPLOADS_DIR"), REPO_ROOT / "uploads"),
        extraction_cache_dir=_resolve_path(
            os.getenv("EXTRACTION_CACHE_DIR"), REPO_ROOT / "extraction" / ".cache"
        ),
        data_dir=_resolve_path(os.getenv("DATA_DIR"), REPO_ROOT / "data_gen" / "output"),
        extracted_bills_path=_resolve_path(
            os.getenv("EXTRACTED_BILLS_PATH"),
            REPO_ROOT / "extraction" / "output" / "round2" / "extracted_image.json",
        ),
        jwt_secret=os.getenv("JWT_SECRET", ""),
        trusted_proxy_hosts=[
            h.strip() for h in os.getenv("TRUSTED_PROXY_HOSTS", "").split(",") if h.strip()
        ],
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return load_settings()
