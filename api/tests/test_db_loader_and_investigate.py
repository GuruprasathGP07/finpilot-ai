"""Acceptance tests for demo loading idempotency, DB validator parity, and finding persistence."""

from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db.models import BillRow, FindingRow, LineItemRow, SupplierRow
from api.services.loader import load_demo_data
from validators.checks import run_all_validators
from validators.loader import load_inputs
from validators.models import ValidatorConfig

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data_gen" / "output"
ROUND2_PATH = REPO_ROOT / "extraction" / "output" / "round2" / "extracted_image.json"


def test_load_demo_data_is_idempotent(db_session: Session) -> None:
    first = load_demo_data(db_session, DATA_DIR, ROUND2_PATH)
    second = load_demo_data(db_session, DATA_DIR, ROUND2_PATH)

    assert first == second
    assert first["suppliers"] == 20
    assert first["bills"] == 150

    assert db_session.scalar(select(func.count()).select_from(SupplierRow)) == 20
    assert db_session.scalar(select(func.count()).select_from(BillRow)) == 150
    assert db_session.scalar(select(func.count()).select_from(LineItemRow)) == first["line_items"]


def test_investigate_seed42_matches_file_based_evaluation(
    db_session: Session,
    client: TestClient,
) -> None:
    load_demo_data(db_session, DATA_DIR, ROUND2_PATH)

    # Compare DB /investigate directly against file-based Stage 3 run_all_validators
    file_inputs = load_inputs(ROUND2_PATH, DATA_DIR)
    file_findings = run_all_validators(
        bills=file_inputs["bills"],
        ledger_entries=file_inputs["ledger_entries"],
        payments=file_inputs["payments"],
        gstr2b_entries=file_inputs["gstr2b_entries"],
        suppliers=file_inputs["suppliers"],
        config=ValidatorConfig(),
    )
    expected_counts = dict(sorted(Counter(f.error_type for f in file_findings).items()))

    resp = client.post("/investigate")
    assert resp.status_code == 200
    body = resp.json()

    assert body["total_findings"] == 104
    assert body["new_findings"] == 104
    assert body["counts_by_type"] == expected_counts
    assert len(body["counts_by_type"]) == 13
    assert all(v == 8 for v in body["counts_by_type"].values())


def test_investigate_is_idempotent_and_preserves_decisions(
    db_session: Session,
    client: TestClient,
) -> None:
    load_demo_data(db_session, DATA_DIR, ROUND2_PATH)

    first = client.post("/investigate")
    assert first.status_code == 200
    assert first.json()["total_findings"] == 104
    assert first.json()["new_findings"] == 104

    findings = client.get("/findings?limit=10").json()["items"]
    approved_id = findings[0]["id"]
    rejected_id = findings[1]["id"]

    r_app = client.post(f"/findings/{approved_id}/decision", json={"decision": "approve"})
    assert r_app.status_code == 200
    app_decided_at = r_app.json()["decided_at"]
    assert r_app.json()["status"] == "approved"
    assert app_decided_at is not None

    r_rej = client.post(f"/findings/{rejected_id}/decision", json={"decision": "reject"})
    assert r_rej.status_code == 200
    rej_decided_at = r_rej.json()["decided_at"]
    assert r_rej.json()["status"] == "rejected"
    assert rej_decided_at is not None

    # Re-running /investigate must not create duplicates or reset decisions
    second = client.post("/investigate")
    assert second.status_code == 200
    assert second.json()["total_findings"] == 104
    assert second.json()["new_findings"] == 0

    total_rows = db_session.scalar(select(func.count()).select_from(FindingRow))
    assert total_rows == 104

    check_app = client.get(f"/findings/{approved_id}").json()
    check_rej = client.get(f"/findings/{rejected_id}").json()
    assert check_app["status"] == "approved"
    assert check_app["decided_at"] == app_decided_at
    assert check_rej["status"] == "rejected"
    assert check_rej["decided_at"] == rej_decided_at
