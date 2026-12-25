"""Interactive CLI to create an initial FinPilot admin user.

Prompts for email, full name, and hidden password (minimum 10 characters).
Never reads a password from environment variables or CLI arguments.
"""

import getpass
from pathlib import Path
import sys

from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api.auth.security import (
    ensure_default_shop,
    hash_password,
    normalize_email,
    record_audit_event,
    validate_new_password,
)
from api.db.models import UserRow
from api.db.session import get_session_factory


def main() -> None:
    if len(sys.argv) > 1:
        print("Error: create_admin.py does not accept CLI arguments. Run interactively.")
        sys.exit(1)

    email = normalize_email(input("Admin email: "))
    if "@" not in email or "." not in email.split("@")[-1]:
        print("Error: please enter a valid email address.")
        sys.exit(1)

    full_name = input("Full name [FinPilot Admin]: ").strip() or "FinPilot Admin"

    password = getpass.getpass("Password (min 10 characters): ")
    err = validate_new_password(password)
    if err:
        print(f"Error: {err}")
        sys.exit(1)

    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("Error: passwords do not match.")
        sys.exit(1)

    session_factory = get_session_factory()
    with session_factory() as session:
        existing = session.scalar(select(UserRow).where(UserRow.email == email))
        if existing is not None:
            print(f"Error: user with email '{email}' already exists.")
            sys.exit(1)

        shop = ensure_default_shop(session)
        admin = UserRow(
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
            role="admin",
            shop_id=shop.id,
            must_change_password=False,
            is_active=True,
        )
        session.add(admin)
        session.flush()
        record_audit_event(session, admin.id, "cli_created_admin")
        session.commit()
        print(f"Created admin account: {admin.email} (id={admin.id}, shop={shop.name})")


if __name__ == "__main__":
    main()
