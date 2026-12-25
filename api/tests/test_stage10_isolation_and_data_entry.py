"""Stage 10 tests: per-shop data isolation (every route + files), data entry, CSV/GSTR-2B imports,
bill review with original preservation, per-shop validator config, audit log, and reset_demo.
"""

from collections.abc import Generator
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from agents.graph import setup_checkpointer_tables
from agents.nodes import BaseAgentLLM
from agents.state import RouterDecision
from api.auth.security import ensure_default_shop, hash_password
from api.db.models import (
    AuditLogRow,
    BillRow,
    FindingRow,
    LedgerEntryRow,
    PaymentRow,
    RefreshTokenRow,
    ShopRow,
    SupplierRow,
    UserRow,
)
from api.db.session import create_session_factory, get_db
from api.db.tenant import TenantRepository
from api.main import create_app
from api.routes.ask import (
    get_agent_db_url,
    get_agent_llm,
    get_agent_session_factory,
    get_rag_answer_fn,
)
from api.routes.uploads import get_bill_extractor_llm, get_file_storage
from api.services.imports import parse_official_gstr2b_json
from api.services.storage import LocalFileStorage
from api.settings import get_settings
from api.tests.conftest import FakeBillExtractorLLM, make_extracted_bill
from scripts.reset_demo import reset_demo_shop

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data_gen" / "output"
ROUND2_PATH = REPO_ROOT / "extraction" / "output" / "round2" / "extracted_image.json"


class _StubAgentLLM(BaseAgentLLM):
    model_name = "stage10-mock-agent"

    def route_question(self, question: str) -> RouterDecision:
        return RouterDecision(route="data", supplier_name=None)

    def write_report(
        self,
        question: str,
        route: str,
        evidence: dict[str, Any],
        retry_feedback: str | None = None,
    ) -> str:
        return "Summary based on shop balances."


def _png_bytes(color: tuple[int, int, int] = (255, 255, 255)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (16, 16), color=color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def multi_tenant_env(
    db_session: Session,
    test_engine: Any,
    test_db_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[dict[str, Any], None, None]:
    """Provide an app with admin + Shop A owner + Shop B owner and isolated temp uploads."""
    setup_checkpointer_tables(test_db_url)
    settings = get_settings()
    uploads_dir = tmp_path / "uploads"
    cache_dir = tmp_path / "cache"
    patched_settings = settings.model_copy(
        update={"uploads_dir": uploads_dir, "extraction_cache_dir": cache_dir}
    )
    monkeypatch.setattr("api.routes.uploads.get_settings", lambda: patched_settings)

    factory: sessionmaker[Session] = create_session_factory(test_engine)
    fake_llm = FakeBillExtractorLLM()

    app = create_app()

    def _ov_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _ov_db
    app.dependency_overrides[get_file_storage] = lambda: LocalFileStorage(uploads_dir)
    app.dependency_overrides[get_bill_extractor_llm] = lambda: fake_llm
    app.dependency_overrides[get_agent_llm] = lambda: _StubAgentLLM()
    app.dependency_overrides[get_rag_answer_fn] = lambda: (
        lambda _q: {
            "answer": "GST rule answer.\n\nDraft for accountant review, not tax advice.",
            "citations": [],
            "refused": False,
            "reason": "ok",
        }
    )
    app.dependency_overrides[get_agent_db_url] = lambda: test_db_url
    app.dependency_overrides[get_agent_session_factory] = lambda: factory

    demo_shop = ensure_default_shop(db_session)
    admin_user = UserRow(
        email="admin@finpilot.local",
        password_hash=hash_password("AdminPass123!"),
        full_name="Platform Admin",
        role="admin",
        shop_id=demo_shop.id,
        must_change_password=False,
        is_active=True,
    )
    db_session.add(admin_user)
    db_session.commit()

    def _login(email: str, password: str) -> dict[str, str]:
        with TestClient(app) as c:
            r = c.post("/auth/login", json={"email": email, "password": password})
            assert r.status_code == 200, r.text
            return {"Authorization": f"Bearer {r.json()['access_token']}"}

    with TestClient(app) as client:
        admin_hdrs = _login("admin@finpilot.local", "AdminPass123!")

        # Create Shop A + Owner A via POST /admin/shops
        r_a = client.post(
            "/admin/shops",
            headers=admin_hdrs,
            json={
                "shop_name": "Alpha Kirana Stores",
                "state_code": "27",
                "gstin": "27AABCS1429B1ZU",
                "timezone": "Asia/Kolkata",
                "owner_email": "owner-a@alpha.local",
                "owner_full_name": "Ananya Iyer",
            },
        )
        assert r_a.status_code == 201, r_a.text
        shop_a_data = r_a.json()
        assert len(shop_a_data["temporary_password"]) == 14
        assert shop_a_data["user"]["must_change_password"] is True

        # Owner A logs in and completes forced password change
        a_temp_hdrs = _login("owner-a@alpha.local", shop_a_data["temporary_password"])
        r_chg_a = client.post(
            "/auth/change-password",
            headers=a_temp_hdrs,
            json={
                "current_password": shop_a_data["temporary_password"],
                "new_password": "AlphaOwnerNew123!",
            },
        )
        assert r_chg_a.status_code == 200, r_chg_a.text
        hdrs_a = _login("owner-a@alpha.local", "AlphaOwnerNew123!")

        # Create Shop B + Owner B via POST /admin/shops
        r_b = client.post(
            "/admin/shops",
            headers=admin_hdrs,
            json={
                "shop_name": "Beta Wholesale Mart",
                "state_code": "29",
                "gstin": "33AABCS1429B1Z1",
                "timezone": "Asia/Kolkata",
                "owner_email": "owner-b@beta.local",
                "owner_full_name": "Bala Nair",
            },
        )
        assert r_b.status_code == 201, r_b.text
        shop_b_data = r_b.json()
        b_temp_hdrs = _login("owner-b@beta.local", shop_b_data["temporary_password"])
        assert (
            client.post(
                "/auth/change-password",
                headers=b_temp_hdrs,
                json={
                    "current_password": shop_b_data["temporary_password"],
                    "new_password": "BetaOwnerNew123!",
                },
            ).status_code
            == 200
        )
        hdrs_b = _login("owner-b@beta.local", "BetaOwnerNew123!")

        yield {
            "client": client,
            "db": db_session,
            "fake_llm": fake_llm,
            "uploads_dir": uploads_dir,
            "admin_hdrs": admin_hdrs,
            "hdrs_a": hdrs_a,
            "hdrs_b": hdrs_b,
            "shop_a": shop_a_data["shop"],
            "shop_b": shop_b_data["shop"],
            "demo_shop": demo_shop,
        }


def test_cross_tenant_isolation_every_route_and_file(multi_tenant_env: dict[str, Any]) -> None:
    """Shop A can NEVER read, modify, delete, decide, or download Shop B's data (always 404)."""
    client: TestClient = multi_tenant_env["client"]
    fake_llm: FakeBillExtractorLLM = multi_tenant_env["fake_llm"]
    hdrs_a = multi_tenant_env["hdrs_a"]
    hdrs_b = multi_tenant_env["hdrs_b"]
    shop_a = multi_tenant_env["shop_a"]
    shop_b = multi_tenant_env["shop_b"]

    # 1. Seed Shop A and Shop B with suppliers (even using the SAME valid GSTIN in both shops!)
    sup_a = client.post(
        "/suppliers",
        headers=hdrs_a,
        json={
            "name": "Alpha Oils",
            "gstin": "27AABCS1429B1ZU",
            "state_code": "27",
            "credit_days": 15,
            "address": "Mumbai",
        },
    )
    assert sup_a.status_code == 201, sup_a.text
    sup_a_id = sup_a.json()["supplier_id"]

    sup_b = client.post(
        "/suppliers",
        headers=hdrs_b,
        json={
            "name": "Beta Spices",
            "gstin": "27AABCS1429B1ZU",  # Same GSTIN allowed in a different shop
            "state_code": "27",
            "credit_days": 7,
            "address": "Bengaluru",
        },
    )
    assert sup_b.status_code == 201, sup_b.text
    sup_b_id = sup_b.json()["supplier_id"]

    # 2. Upload bills for Shop A and Shop B (with intentional invalid GSTIN so /investigate creates findings)
    fake_llm.parsed = make_extracted_bill(
        supplier_gstin="27INVALID0000A1",
        invoice_number="A-INV-001",
        supplier_name="Alpha Oils",
        subtotal=5000.0,
        cgst=450.0,
        sgst=450.0,
    )
    up_a = client.post(
        "/bills/upload",
        headers=hdrs_a,
        files={"file": ("a.png", _png_bytes((200, 10, 10)), "image/png")},
    )
    assert up_a.status_code == 201, up_a.text
    bill_a = up_a.json()["bill"]
    assert bill_a["source_file"].startswith(f"uploads/{shop_a['id']}/")

    fake_llm.parsed = make_extracted_bill(
        supplier_gstin="29INVALID0000B2",
        invoice_number="B-INV-001",
        supplier_name="Beta Spices",
        subtotal=8000.0,
        cgst=720.0,
        sgst=720.0,
    )
    up_b = client.post(
        "/bills/upload",
        headers=hdrs_b,
        files={"file": ("b.png", _png_bytes((10, 10, 200)), "image/png")},
    )
    assert up_b.status_code == 201, up_b.text
    bill_b = up_b.json()["bill"]
    assert bill_b["source_file"].startswith(f"uploads/{shop_b['id']}/")

    # 3. Create ledger entries & payments in both shops
    led_a = client.post(
        "/ledger-entries",
        headers=hdrs_a,
        json={
            "supplier_id": sup_a_id,
            "invoice_number": "A-INV-001",
            "entry_date": "2026-08-01",
            "due_date": "2026-08-16",
            "amount": 5900.0,
            "paid_amount": 0.0,
            "status": "unpaid",
            "bill_id": bill_a["bill_id"],
        },
    )
    assert led_a.status_code == 201, led_a.text
    led_b = client.post(
        "/ledger-entries",
        headers=hdrs_b,
        json={
            "supplier_id": sup_b_id,
            "invoice_number": "B-INV-001",
            "entry_date": "2026-08-02",
            "due_date": "2026-08-17",
            "amount": 9440.0,
            "paid_amount": 0.0,
            "status": "unpaid",
            "bill_id": bill_b["bill_id"],
        },
    )
    assert led_b.status_code == 201, led_b.text
    led_b_id = led_b.json()["ledger_id"]

    pay_b = client.post(
        "/payments",
        headers=hdrs_b,
        json={
            "supplier_id": sup_b_id,
            "bill_id": bill_b["bill_id"],
            "payment_date": "2026-08-05",
            "amount": 2000.0,
            "mode": "UPI",
            "reference": "UTR-B-1",
        },
    )
    assert pay_b.status_code == 201, pay_b.text
    pay_b_id = pay_b.json()["payment_id"]

    # 4. Import a GSTR-2B row in Shop B
    gstr_csv = (
        "supplier_gstin,invoice_number,invoice_date,taxable_value,cgst,sgst,igst,invoice_value\n"
        "27AABCS1429B1ZU,B-INV-001,2026-08-10,8000,720,720,0,9440\n"
    )
    r_gstr_b = client.post(
        "/imports/gstr2b/confirm",
        headers=hdrs_b,
        files={"file": ("gstr2b.csv", gstr_csv.encode("utf-8"), "text/csv")},
    )
    assert r_gstr_b.status_code == 200, r_gstr_b.text
    assert r_gstr_b.json()["inserted"] == 1

    # 5. Findings in both shops
    assert client.post("/investigate", headers=hdrs_a).status_code == 200
    assert client.post("/investigate", headers=hdrs_b).status_code == 200
    findings_b = client.get("/findings", headers=hdrs_b).json()["items"]
    assert len(findings_b) >= 1
    finding_b_id = findings_b[0]["id"]

    # 6. Agent run thread in Shop B
    ask_b = client.post("/ask", headers=hdrs_b, json={"question": "What are my balances?"})
    assert ask_b.status_code == 200
    thread_b_id = ask_b.json()["thread_id"]

    # --- CROSS-TENANT ASSERTIONS: Shop A trying to access Shop B's IDs MUST get 404 ---
    # Suppliers
    assert client.put(f"/suppliers/{sup_b_id}", headers=hdrs_a, json={"name": "Hacked"}).status_code == 404
    assert client.post(f"/suppliers/{sup_b_id}/deactivate", headers=hdrs_a).status_code == 404
    # Bills + File route + Edit route
    assert client.get(f"/bills/{bill_b['bill_id']}", headers=hdrs_a).status_code == 404
    assert client.get(f"/bills/{bill_b['bill_id']}/file", headers=hdrs_a).status_code == 404
    assert (
        client.put(f"/bills/{bill_b['bill_id']}", headers=hdrs_a, json={"supplier_name": "Hacked"}).status_code
        == 404
    )
    # Shop B CAN download its own file
    r_own_file = client.get(f"/bills/{bill_b['bill_id']}/file", headers=hdrs_b)
    assert r_own_file.status_code == 200
    assert r_own_file.headers["content-type"].startswith("image/png")

    # Ledger entries
    assert (
        client.put(f"/ledger-entries/{led_b_id}", headers=hdrs_a, json={"amount": 1.0}).status_code
        == 404
    )
    assert client.delete(f"/ledger-entries/{led_b_id}", headers=hdrs_a).status_code == 404

    # Payments
    assert client.put(f"/payments/{pay_b_id}", headers=hdrs_a, json={"amount": 1.0}).status_code == 404
    assert client.delete(f"/payments/{pay_b_id}", headers=hdrs_a).status_code == 404

    # Findings & finding decision
    assert client.get(f"/findings/{finding_b_id}", headers=hdrs_a).status_code == 404
    assert (
        client.post(
            f"/findings/{finding_b_id}/decision", headers=hdrs_a, json={"decision": "approve"}
        ).status_code
        == 404
    )

    # Agent /decide on Shop B's thread
    assert (
        client.post("/decide", headers=hdrs_a, json={"thread_id": thread_b_id, "decision": "approve"}).status_code
        == 404
    )

    # --- LIST ENDPOINTS: Shop A must NEVER see any Shop B records ---
    a_sups = [s["supplier_id"] for s in client.get("/suppliers", headers=hdrs_a).json()["items"]]
    assert sup_a_id in a_sups and sup_b_id not in a_sups

    a_bills = [b["bill_id"] for b in client.get("/bills", headers=hdrs_a).json()["items"]]
    assert bill_a["bill_id"] in a_bills and bill_b["bill_id"] not in a_bills

    a_led = [e["ledger_id"] for e in client.get("/ledger-entries", headers=hdrs_a).json()["items"]]
    assert led_b_id not in a_led

    a_pay = [p["payment_id"] for p in client.get("/payments", headers=hdrs_a).json()["items"]]
    assert pay_b_id not in a_pay

    a_gstr = client.get("/gstr2b-entries", headers=hdrs_a).json()["items"]
    assert a_gstr == []

    a_findings = [f["id"] for f in client.get("/findings", headers=hdrs_a).json()["items"]]
    assert finding_b_id not in a_findings

    a_runs = [r["thread_id"] for r in client.get("/runs", headers=hdrs_a).json()["items"]]
    assert thread_b_id not in a_runs

    a_bal_sups = [b["supplier_id"] for b in client.get("/balances", headers=hdrs_a).json()["items"]]
    assert sup_b_id not in a_bal_sups

    a_due_sups = [d["supplier_id"] for d in client.get("/due-this-week", headers=hdrs_a).json()["items"]]
    assert sup_b_id not in a_due_sups


def test_per_shop_validator_config_demo_vs_real_shop(multi_tenant_env: dict[str, Any]) -> None:
    """Demo shop keeps fixed 2026-08-15 as_of_date; real shop uses today in shop timezone."""
    client: TestClient = multi_tenant_env["client"]
    db: Session = multi_tenant_env["db"]
    hdrs_a = multi_tenant_env["hdrs_a"]
    admin_hdrs = multi_tenant_env["admin_hdrs"]
    shop_a = multi_tenant_env["shop_a"]
    demo_shop = multi_tenant_env["demo_shop"]

    meta_demo = client.get("/meta", headers=admin_hdrs).json()
    assert meta_demo["as_of_date"] == "2026-08-15"
    assert meta_demo["shop_state_code"] == "33"

    expected_today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    meta_a = client.get("/meta", headers=hdrs_a).json()
    assert meta_a["as_of_date"] == expected_today
    assert meta_a["shop_state_code"] == "27"
    assert meta_a["shop_name"] == "Alpha Kirana Stores"

    # Direct repository verification
    demo_cfg = TenantRepository(db, demo_shop.id).validator_config()
    real_cfg = TenantRepository(db, shop_a["id"]).validator_config()
    assert demo_cfg.as_of_date.isoformat() == "2026-08-15"
    assert real_cfg.as_of_date.isoformat() == expected_today
    assert real_cfg.shop_state_code == "27"


def test_suppliers_ledger_payments_crud_and_audit_log(multi_tenant_env: dict[str, Any]) -> None:
    """Suppliers CRUD + GSTIN validation + deactivate; Ledger & Payments CRUD; audit log recorded."""
    client: TestClient = multi_tenant_env["client"]
    db: Session = multi_tenant_env["db"]
    hdrs_a = multi_tenant_env["hdrs_a"]
    shop_a = multi_tenant_env["shop_a"]

    # Overview starts empty for a brand-new shop (onboarding trigger)
    ov0 = client.get("/overview", headers=hdrs_a).json()
    assert ov0["suppliers_count"] == 0
    assert ov0["bills_count"] == 0
    assert ov0["ledger_entries_count"] == 0
    assert ov0["is_demo_shop"] is False

    # Invalid GSTIN rejected with 422
    r_bad = client.post(
        "/suppliers",
        headers=hdrs_a,
        json={"name": "Bad GSTIN Co", "gstin": "27INVALID000000", "state_code": "27", "credit_days": 15},
    )
    assert r_bad.status_code == 422
    assert r_bad.json()["error"]["code"] == "invalid_gstin"

    # Create valid supplier
    r_sup = client.post(
        "/suppliers",
        headers=hdrs_a,
        json={"name": "Kaveri Foods", "gstin": "27AABCS1429B1ZU", "state_code": "27", "credit_days": 15},
    )
    assert r_sup.status_code == 201
    sup_id = r_sup.json()["supplier_id"]

    # Duplicate GSTIN in same shop -> 409
    r_dup = client.post(
        "/suppliers",
        headers=hdrs_a,
        json={"name": "Kaveri Dup", "gstin": "27AABCS1429B1ZU", "state_code": "27", "credit_days": 7},
    )
    assert r_dup.status_code == 409

    # Edit & deactivate supplier
    r_ed = client.put(f"/suppliers/{sup_id}", headers=hdrs_a, json={"name": "Kaveri Foods Pvt Ltd", "credit_days": 7})
    assert r_ed.status_code == 200
    assert r_ed.json()["name"] == "Kaveri Foods Pvt Ltd"
    assert r_ed.json()["credit_days"] == 7

    r_deact = client.post(f"/suppliers/{sup_id}/deactivate", headers=hdrs_a)
    assert r_deact.status_code == 200
    assert r_deact.json()["is_active"] is False

    # Ledger entry CRUD
    r_le = client.post(
        "/ledger-entries",
        headers=hdrs_a,
        json={
            "supplier_id": sup_id,
            "invoice_number": "INV-100",
            "entry_date": "2026-08-10",
            "due_date": "2026-08-25",
            "amount": 1500.0,
            "paid_amount": 0.0,
            "status": "unpaid",
        },
    )
    assert r_le.status_code == 201, r_le.text
    le_id = r_le.json()["ledger_id"]
    assert client.put(f"/ledger-entries/{le_id}", headers=hdrs_a, json={"amount": 1600.0}).json()["amount"] == 1600.0
    assert client.delete(f"/ledger-entries/{le_id}", headers=hdrs_a).status_code == 200

    # Payment CRUD
    r_pay = client.post(
        "/payments",
        headers=hdrs_a,
        json={
            "supplier_id": sup_id,
            "payment_date": "2026-08-12",
            "amount": 500.0,
            "mode": "NEFT",
            "reference": "UTR12345",
        },
    )
    assert r_pay.status_code == 201, r_pay.text
    pay_id = r_pay.json()["payment_id"]
    assert client.put(f"/payments/{pay_id}", headers=hdrs_a, json={"amount": 600.0}).json()["amount"] == 600.0
    assert client.delete(f"/payments/{pay_id}", headers=hdrs_a).status_code == 200

    # Audit log must contain create, edit, deactivate, and delete actions for shop_a
    actions = set(
        db.scalars(select(AuditLogRow.action).where(AuditLogRow.shop_id == shop_a["id"])).all()
    )
    expected_actions = {
        "supplier_created",
        "supplier_updated",
        "supplier_deactivated",
        "ledger_entry_created",
        "ledger_entry_updated",
        "ledger_entry_deleted",
        "payment_created",
        "payment_updated",
        "payment_deleted",
    }
    assert expected_actions.issubset(actions)


def test_csv_imports_preview_confirm_duplicates_and_gstr2b_placeholder(
    multi_tenant_env: dict[str, Any],
) -> None:
    """CSV templates, preview (saves nothing), confirm (skips duplicates), and GSTR-2B JSON placeholder."""
    client: TestClient = multi_tenant_env["client"]
    hdrs_a = multi_tenant_env["hdrs_a"]

    sup = client.post(
        "/suppliers",
        headers=hdrs_a,
        json={"name": "Sunrise Agro", "gstin": "27AABCS1429B1ZU", "state_code": "27", "credit_days": 15},
    ).json()
    sup_id = sup["supplier_id"]

    # Templates exist for all 3 kinds
    for kind in ("ledger", "payments", "gstr2b"):
        r_tpl = client.get(f"/imports/templates/{kind}", headers=hdrs_a)
        assert r_tpl.status_code == 200
        assert "text/csv" in r_tpl.headers["content-type"]

    # Ledger CSV with 1 valid row, 1 duplicate row, and 1 invalid row
    ledger_csv = (
        "supplier_id,invoice_number,entry_date,due_date,amount,paid_amount,status,bill_id\n"
        f"{sup_id},INV-500,2026-08-01,2026-08-16,1200,0,unpaid,\n"
        f"{sup_id},INV-500,2026-08-01,2026-08-16,1200,0,unpaid,\n"
        f"NO-SUCH-SUP,INV-501,bad-date,2026-08-16,-50,0,unpaid,\n"
    )
    r_prev = client.post(
        "/imports/ledger/preview",
        headers=hdrs_a,
        files={"file": ("ledger.csv", ledger_csv.encode("utf-8"), "text/csv")},
    )
    assert r_prev.status_code == 200, r_prev.text
    prev = r_prev.json()
    assert prev["valid_count"] == 1
    assert prev["duplicate_count"] == 1
    assert prev["error_count"] == 1
    # Preview must save NOTHING
    assert client.get("/ledger-entries", headers=hdrs_a).json()["total"] == 0

    # Confirm saves only the 1 valid row and reports 1 duplicate + 1 error
    r_conf = client.post(
        "/imports/ledger/confirm",
        headers=hdrs_a,
        files={"file": ("ledger.csv", ledger_csv.encode("utf-8"), "text/csv")},
    )
    assert r_conf.status_code == 200, r_conf.text
    conf = r_conf.json()
    assert conf["inserted"] == 1
    assert conf["skipped_duplicates"] == 1
    assert conf["error_count"] == 1
    assert client.get("/ledger-entries", headers=hdrs_a).json()["total"] == 1

    # Re-importing the same CSV skips the already-saved row as duplicate
    r_conf2 = client.post(
        "/imports/ledger/confirm",
        headers=hdrs_a,
        files={"file": ("ledger.csv", ledger_csv.encode("utf-8"), "text/csv")},
    )
    assert r_conf2.json()["inserted"] == 0
    assert r_conf2.json()["skipped_duplicates"] == 2

    # Payments CSV confirm
    pay_csv = (
        "supplier_id,bill_id,payment_date,amount,mode,reference\n"
        f"{sup_id},,2026-08-03,1200,UPI,UTR-99\n"
    )
    r_pconf = client.post(
        "/imports/payments/confirm",
        headers=hdrs_a,
        files={"file": ("payments.csv", pay_csv.encode("utf-8"), "text/csv")},
    )
    assert r_pconf.status_code == 200, r_pconf.text
    assert r_pconf.json()["inserted"] == 1

    # GSTR-2B CSV preview & confirm
    gstr_csv = (
        "supplier_gstin,invoice_number,invoice_date,taxable_value,cgst,sgst,igst,invoice_value\n"
        "27AABCS1429B1ZU,INV-500,2026-08-01,1000,90,90,0,1180\n"
    )
    r_gconf = client.post(
        "/imports/gstr2b/confirm",
        headers=hdrs_a,
        files={"file": ("gstr2b.csv", gstr_csv.encode("utf-8"), "text/csv")},
    )
    assert r_gconf.status_code == 200, r_gconf.text
    assert r_gconf.json()["inserted"] == 1
    assert client.get("/gstr2b-entries", headers=hdrs_a).json()["total"] == 1

    # Official GSTR-2B JSON parser placeholder must explicitly raise NotImplementedError
    with pytest.raises(NotImplementedError):
        parse_official_gstr2b_json({})


def test_bill_review_edit_preserves_original_and_reruns_validators(
    multi_tenant_env: dict[str, Any],
) -> None:
    """Editing extracted bill fields preserves original_extracted, logs editor, and re-runs validators."""
    client: TestClient = multi_tenant_env["client"]
    fake_llm: FakeBillExtractorLLM = multi_tenant_env["fake_llm"]
    hdrs_a = multi_tenant_env["hdrs_a"]

    # Upload bill with invalid GSTIN -> triggers invalid_gstin finding
    fake_llm.parsed = make_extracted_bill(
        supplier_gstin="27BADGSTIN00001",
        invoice_number="REV-001",
        supplier_name="Review Supplier",
        subtotal=1000.0,
        cgst=90.0,
        sgst=90.0,
    )
    up = client.post(
        "/bills/upload",
        headers=hdrs_a,
        files={"file": ("review.png", _png_bytes((50, 50, 50)), "image/png")},
    )
    assert up.status_code == 201
    bill_id = up.json()["bill"]["bill_id"]

    # Edit the bill to fix the GSTIN
    r_edit = client.put(
        f"/bills/{bill_id}",
        headers=hdrs_a,
        json={"supplier_gstin": "27AABCS1429B1ZU", "supplier_name": "Review Supplier Corrected"},
    )
    assert r_edit.status_code == 200, r_edit.text
    body = r_edit.json()
    bill = body["bill"]
    assert bill["supplier_gstin"] == "27AABCS1429B1ZU"
    assert bill["supplier_name"] == "Review Supplier Corrected"
    assert bill["original_extracted"]["supplier_gstin"] == "27BADGSTIN00001"
    assert bill["original_extracted"]["supplier_name"] == "Review Supplier"
    assert bill["edited_by_user_id"] is not None
    assert bill["edited_at"] is not None
    assert len(bill["edit_history"]) == 2
    assert {h["field"] for h in bill["edit_history"]} == {"supplier_gstin", "supplier_name"}
    assert body["investigation"]["total_findings"] >= 0


def test_reset_demo_reloads_demo_without_touching_shops_users_or_tokens(
    db_session: Session,
) -> None:
    """reset_demo_shop reloads SEED=42 for demo shop while preserving shops, users, and refresh_tokens."""
    demo_shop = ensure_default_shop(db_session)
    user = UserRow(
        email="keep-me@finpilot.local",
        password_hash=hash_password("KeepMePass123!"),
        full_name="Keep User",
        role="owner",
        shop_id=demo_shop.id,
        must_change_password=False,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    db_session.add(
        RefreshTokenRow(
            user_id=user.id,
            token_hash="a" * 64,
            expires_at=datetime(2099, 1, 1, tzinfo=ZoneInfo("UTC")),
        )
    )
    # Add a fake extra bill to simulate smoke residue
    db_session.add(
        BillRow(
            shop_id=demo_shop.id,
            bill_id="UPL-SMOKE-RESIDUE",
            invoice_number="SMOKE-999",
            supplier_name="Residue",
            grand_total=100.0,
        )
    )
    db_session.commit()

    result = reset_demo_shop(db_session, DATA_DIR, ROUND2_PATH)
    assert result["demo_shop_id"] == demo_shop.id
    assert result["loaded"]["suppliers"] == 20
    assert result["loaded"]["bills"] == 150
    assert result["findings"] == 104

    # Residue bill is gone
    assert db_session.scalar(select(BillRow).where(BillRow.bill_id == "UPL-SMOKE-RESIDUE")) is None
    # Shops, users, and refresh tokens are untouched
    assert db_session.scalar(select(func.count()).select_from(ShopRow)) == 1
    assert db_session.scalar(select(func.count()).select_from(UserRow)) == 1
    assert db_session.scalar(select(func.count()).select_from(RefreshTokenRow)) == 1
    assert db_session.scalar(select(func.count()).select_from(FindingRow)) == 104
