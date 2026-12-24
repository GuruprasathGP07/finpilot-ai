"""Load synthetic demo data (SEED=42) and round2 extraction results into PostgreSQL."""

import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api.db.session import get_session_factory
from api.services.loader import load_demo_data
from api.settings import get_settings


def main() -> None:
    settings = get_settings()
    session_factory = get_session_factory()
    with session_factory() as session:
        counts = load_demo_data(
            session=session,
            data_dir=settings.data_dir,
            extracted_bills_path=settings.extracted_bills_path,
        )
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
