"""Create the isolated PostgreSQL test database (finpilot_test) and enable pgvector."""

from pathlib import Path
import sys

from sqlalchemy.engine import make_url
import psycopg
from psycopg import sql

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api.settings import get_settings


def ensure_test_database(test_database_url: str | None = None) -> str:
    """Ensure the test database exists and has the pgvector extension enabled."""
    sa_url = make_url(test_database_url or get_settings().test_database_url)
    target_db = sa_url.database
    if not target_db:
        raise ValueError("TEST_DATABASE_URL must specify a database name.")

    admin_url = sa_url.set(drivername="postgresql", database="postgres").render_as_string(
        hide_password=False
    )
    with psycopg.connect(admin_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
            exists = cur.fetchone() is not None
            if not exists:
                cur.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target_db))
                )

    test_pg_url = sa_url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(test_pg_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")

    return target_db


def main() -> None:
    db_name = ensure_test_database()
    print(f"Test database ready with pgvector: {db_name}")


if __name__ == "__main__":
    main()
