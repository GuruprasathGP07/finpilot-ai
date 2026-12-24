"""Stage 5a REST API endpoint tests (isolated finpilot_test DB, mocked LLM, no network)."""

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from api.services.loader import load_demo_data
from api.tests.conftest import FakeBillExtractorLLM, make_extracted_bill
from validators.loader import load_inputs
from validators.models import ValidatorConfig
from validators.queries import get_due_this_week, get_supplier_balances

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data_gen" / "output"
ROUND2_PATH = REPO_ROOT / "extraction" / "output" / "round2" / "extracted_image.json"


def _make_png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (16, 16), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _make_jpg_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (16, 16), color=(255, 255, 255)).save(buf, format="JPEG")
    return buf.getvalue()


def _make_pdf_bytes() -> bytes:
    sample_pdfs = sorted((DATA_DIR / "bills").glob("*.pdf"))
    assert sample_pdfs, "Expected at least one demo PDF in data_gen/output/bills"
    return sample_pdfs[0].read_bytes()


def test_health_and_meta(client: TestClient) -> None:
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok", "db": True}

    r_meta = client.get("/meta")
    assert r_meta.status_code == 200
    meta = r_meta.json()
    assert meta["shop_state_code"] == "33"
    assert meta["as_of_date"] == "2026-08-15"
    assert "shop_name" in meta and meta["shop_name"]
    assert "data_source" in meta and meta["data_source"]


def test_suppliers_bills_and_filters(db_session: Session, client: TestClient) -> None:
    load_demo_data(db_session, DATA_DIR, ROUND2_PATH)

    r_sup = client.get("/suppliers?limit=5&offset=0")
    assert r_sup.status_code == 200
    sup_body = r_sup.json()
    assert sup_body["total"] == 20
    assert sup_body["limit"] == 5
    assert sup_body["offset"] == 0
    assert len(sup_body["items"]) == 5

    first_sup_id = sup_body["items"][0]["supplier_id"]
    r_bills = client.get(f"/bills?supplier_id={first_sup_id}&limit=10&offset=0")
    assert r_bills.status_code == 200
    bills_body = r_bills.json()
    assert bills_body["total"] > 0
    assert all(b["supplier_id"] == first_sup_id for b in bills_body["items"])

    r_date = client.get("/bills?date_from=2026-05-01&date_to=2026-05-31&limit=200")
    assert r_date.status_code == 200
    for b in r_date.json()["items"]:
        assert "2026-05-01" <= b["bill_date"] <= "2026-05-31"

    bill_id = bills_body["items"][0]["bill_id"]
    r_detail = client.get(f"/bills/{bill_id}")
    assert r_detail.status_code == 200
    detail = r_detail.json()
    assert detail["bill_id"] == bill_id
    assert len(detail["items"]) > 0
    assert "supplier_gstin" in detail["confidences"]

    r_missing = client.get("/bills/DOES-NOT-EXIST")
    assert r_missing.status_code == 404
    assert r_missing.json()["error"]["code"] == "bill_not_found"


def test_findings_filters_and_decisions(db_session: Session, client: TestClient) -> None:
    load_demo_data(db_session, DATA_DIR, ROUND2_PATH)
    client.post("/investigate")

    r_all = client.get("/findings?error_type=invalid_gstin")
    assert r_all.status_code == 200
    body = r_all.json()
    assert body["total"] == 8
    assert all(f["error_type"] == "invalid_gstin" for f in body["items"])

    target = body["items"][0]
    target_bill = target["record_ids"][0]
    r_by_bill = client.get(f"/findings?bill_id={target_bill}")
    assert r_by_bill.status_code == 200
    assert any(f["id"] == target["id"] for f in r_by_bill.json()["items"])

    r_dec = client.post(f"/findings/{target['id']}/decision", json={"decision": "approve"})
    assert r_dec.status_code == 200
    assert r_dec.json()["status"] == "approved"

    r_dup = client.post(f"/findings/{target['id']}/decision", json={"decision": "reject"})
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "already_decided"

    r_approved = client.get("/findings?status=approved")
    assert r_approved.status_code == 200
    assert r_approved.json()["total"] == 1

    r_bad = client.post(f"/findings/{target['id']}/decision", json={"decision": "maybe"})
    assert r_bad.status_code == 422
    assert r_bad.json()["error"]["code"] == "validation_error"

    r_nf = client.get("/findings/999999")
    assert r_nf.status_code == 404
    assert r_nf.json()["error"]["code"] == "finding_not_found"


def test_balances_and_due_this_week_match_validator_queries(
    db_session: Session,
    client: TestClient,
) -> None:
    load_demo_data(db_session, DATA_DIR, ROUND2_PATH)
    cfg = ValidatorConfig()
    inputs = load_inputs(ROUND2_PATH, DATA_DIR)

    exp_balances = get_supplier_balances(
        inputs["bills"],
        inputs["ledger_entries"],
        inputs["payments"],
        inputs["suppliers"],
        amount_tolerance=cfg.amount_tolerance,
    )
    exp_due = get_due_this_week(
        inputs["bills"],
        inputs["ledger_entries"],
        inputs["payments"],
        inputs["suppliers"],
        as_of_date=cfg.as_of_date,
        window_days=7,
        amount_tolerance=cfg.amount_tolerance,
    )

    r_bal = client.get("/balances?limit=200")
    assert r_bal.status_code == 200
    assert r_bal.json()["total"] == len(exp_balances)
    assert r_bal.json()["items"] == exp_balances

    r_due = client.get("/due-this-week?limit=200")
    assert r_due.status_code == 200
    assert r_due.json()["total"] == len(exp_due)
    assert r_due.json()["items"] == exp_due


def test_upload_valid_png_and_flags(
    client: TestClient,
    fake_llm: FakeBillExtractorLLM,
    tmp_path: Path,
) -> None:
    fake_llm.parsed = make_extracted_bill(supplier_gstin="33AABCS1429B1Z1", gstin_conf=0.99)
    r = client.post(
        "/bills/upload",
        files={"file": ("my_original_bill.png", _make_png_bytes(), "image/png")},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["possibly_misread"] is False
    assert body["flags"] == []
    assert body["from_cache"] is False
    assert fake_llm.calls == 1
    assert "my_original_bill" not in body["bill"]["source_file"]
    assert body["bill"]["source_file"].startswith("uploads/")
    assert body["bill"]["source_file"].endswith(".png")
    assert (tmp_path / body["bill"]["source_file"]).exists()

    # Uploading the exact same file again hits disk cache
    r2 = client.post(
        "/bills/upload",
        files={"file": ("another_name.png", _make_png_bytes(), "image/png")},
    )
    assert r2.status_code == 201
    assert r2.json()["from_cache"] is True
    assert fake_llm.calls == 1


def test_upload_flags_possibly_misread_on_short_gstin_and_low_conf(
    client: TestClient,
    fake_llm: FakeBillExtractorLLM,
) -> None:
    fake_llm.parsed = make_extracted_bill(supplier_gstin="29YJFF2698P6Z7", gstin_conf=0.95)
    r_short = client.post(
        "/bills/upload",
        files={"file": ("short.jpg", _make_jpg_bytes(), "image/jpeg")},
    )
    assert r_short.status_code == 201
    assert r_short.json()["possibly_misread"] is True
    assert "possibly_misread" in r_short.json()["flags"]

    fake_llm.parsed = make_extracted_bill(supplier_gstin="33AABCS1429B1Z1", gstin_conf=0.75)
    r_low = client.post(
        "/bills/upload",
        files={"file": ("low_conf.pdf", _make_pdf_bytes(), "application/pdf")},
    )
    assert r_low.status_code == 201
    assert r_low.json()["possibly_misread"] is True
    assert "possibly_misread" in r_low.json()["flags"]


def test_upload_rejects_bad_signature_empty_and_oversized(client: TestClient) -> None:
    r_empty = client.post(
        "/bills/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert r_empty.status_code == 400
    assert r_empty.json()["error"]["code"] == "empty_file"

    r_fake = client.post(
        "/bills/upload",
        files={"file": ("spoof.pdf", b"not actually a pdf file", "application/pdf")},
    )
    assert r_fake.status_code == 415
    assert r_fake.json()["error"]["code"] == "unsupported_file_type"

    oversized = b"%PDF-1.4\n" + (b"0" * (10 * 1024 * 1024 + 10))
    r_big = client.post(
        "/bills/upload",
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert r_big.status_code == 413
    assert r_big.json()["error"]["code"] == "file_too_large"
