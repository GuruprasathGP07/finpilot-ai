"""End-to-end HTTP smoke walkthrough against isolated finpilot_test DB (mocked Gemini, no network)."""

from collections.abc import Generator
from io import BytesIO
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.graph import setup_checkpointer_tables
from agents.nodes import BaseAgentLLM
from agents.state import RouterDecision
from api.auth.security import ensure_default_shop, hash_password
from api.db.models import Base, UserRow
from api.db.session import create_db_engine, create_session_factory, get_db
from api.main import create_app
from api.routes.ask import (
    get_agent_db_url,
    get_agent_llm,
    get_agent_session_factory,
    get_rag_answer_fn,
)
from api.routes.uploads import get_bill_extractor_llm, get_file_storage
from api.services.loader import load_demo_data
from api.services.storage import LocalFileStorage
from api.settings import get_settings
from extraction.llm import BaseBillExtractorLLM, LLMResponse
from extraction.models import (
    ExtractedBillSchema,
    ExtractedFloat,
    ExtractedInt,
    ExtractedLineItem,
    ExtractedString,
)
from scripts.create_test_db import ensure_test_database


class _SmokeBillLLM(BaseBillExtractorLLM):
    model_name = "smoke-mock-gemini"

    def _schema(self) -> ExtractedBillSchema:
        return ExtractedBillSchema(
            invoice_number=ExtractedString(value="SMOKE-INV-101", confidence=0.99),
            bill_date=ExtractedString(value="2026-08-10", confidence=0.99),
            due_date=ExtractedString(value="2026-08-25", confidence=0.98),
            supplier_name=ExtractedString(value="Smoke Supplier", confidence=0.99),
            supplier_gstin=ExtractedString(value="33AABCS1429B1Z1", confidence=0.99),
            buyer_gstin=ExtractedString(value="33AABCS1429B1Z1", confidence=0.99),
            subtotal=ExtractedFloat(value=1000.0, confidence=0.99),
            cgst_total=ExtractedFloat(value=90.0, confidence=0.99),
            sgst_total=ExtractedFloat(value=90.0, confidence=0.99),
            igst_total=ExtractedFloat(value=0.0, confidence=0.99),
            tax_total=ExtractedFloat(value=180.0, confidence=0.99),
            grand_total=ExtractedFloat(value=1180.0, confidence=0.99),
            items=[
                ExtractedLineItem(
                    description=ExtractedString(value="Cooking Oil", confidence=0.99),
                    hsn_code=ExtractedString(value="1512", confidence=0.99),
                    quantity=ExtractedInt(value=1, confidence=0.99),
                    unit_price=ExtractedFloat(value=1000.0, confidence=0.99),
                    taxable_value=ExtractedFloat(value=1000.0, confidence=0.99),
                    gst_rate=ExtractedFloat(value=18.0, confidence=0.99),
                    cgst=ExtractedFloat(value=90.0, confidence=0.99),
                    sgst=ExtractedFloat(value=90.0, confidence=0.99),
                    igst=ExtractedFloat(value=0.0, confidence=0.99),
                    line_total=ExtractedFloat(value=1180.0, confidence=0.99),
                )
            ],
        )

    def extract_from_images(
        self, images_png: list[bytes], system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        return LLMResponse(parsed=self._schema(), tokens_in=50, tokens_out=80)

    def extract_from_text(
        self, pdf_text: str, system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        return LLMResponse(parsed=self._schema(), tokens_in=50, tokens_out=80)


class _SmokeAgentLLM(BaseAgentLLM):
    model_name = "smoke-mock-agent"

    def route_question(self, question: str) -> RouterDecision:
        return RouterDecision(route="gst", supplier_name=None)

    def write_report(
        self,
        question: str,
        route: str,
        evidence: dict[str, Any],
        retry_feedback: str | None = None,
    ) -> str:
        return "Summary based on evidence."


def _smoke_rag_answer(_question: str) -> dict[str, Any]:
    return {
        "answer": "Under Section 16(2), payment must be made within 180 days [1].\n\nDraft for accountant review, not tax advice.",
        "citations": [
            {
                "document": "CGST_Act_2017.pdf",
                "section": "Section 16",
                "page": 38,
                "excerpt": "within a period of one hundred and eighty days from the date of issue of invoice",
            }
        ],
        "refused": False,
        "reason": "ok",
    }


def _png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (16, 16), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def run_smoke_e2e() -> None:
    """Execute upload -> edit -> investigate -> approve -> ask -> decide against finpilot_test only."""
    settings = get_settings()
    dev_url = settings.database_url
    test_url = settings.test_database_url
    if test_url.rstrip("/") == dev_url.rstrip("/"):
        raise RuntimeError(
            "Refusing to run smoke_e2e against the development database; "
            "TEST_DATABASE_URL must differ from DATABASE_URL."
        )
    ensure_test_database(test_url)

    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = test_url
    get_settings.cache_clear()

    alembic_cfg = Config(str(REPO_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_url)
    command.upgrade(alembic_cfg, "head")
    setup_checkpointer_tables(test_url)

    engine = create_db_engine(test_url)
    try:
        table_names = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
        with engine.begin() as conn:
            conn.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))
            conn.execute(
                text("TRUNCATE TABLE checkpoint_writes, checkpoint_blobs, checkpoints CASCADE")
            )

        factory = create_session_factory(engine)
        with factory() as seed_session:
            shop = ensure_default_shop(seed_session)
            load_demo_data(
                seed_session,
                settings.data_dir,
                settings.extracted_bills_path,
                shop_id=shop.id,
            )
            seed_session.add(
                UserRow(
                    email="smoke-owner@finpilot.local",
                    password_hash=hash_password("SmokeOwnerPass1!"),
                    full_name="Arjun Sharma",
                    role="owner",
                    shop_id=shop.id,
                    must_change_password=False,
                    is_active=True,
                )
            )
            seed_session.commit()
            demo_shop_id = shop.id

        with tempfile.TemporaryDirectory(prefix="finpilot_smoke_") as tmpdir:
            tmp_root = Path(tmpdir)
            app = create_app()

            def _ov_db() -> Generator[Session, None, None]:
                s = factory()
                try:
                    yield s
                finally:
                    s.close()

            app.dependency_overrides[get_db] = _ov_db
            app.dependency_overrides[get_file_storage] = lambda: LocalFileStorage(
                tmp_root / "uploads"
            )
            app.dependency_overrides[get_bill_extractor_llm] = lambda: _SmokeBillLLM()
            app.dependency_overrides[get_agent_llm] = lambda: _SmokeAgentLLM()
            app.dependency_overrides[get_rag_answer_fn] = lambda: _smoke_rag_answer
            app.dependency_overrides[get_agent_db_url] = lambda: test_url
            app.dependency_overrides[get_agent_session_factory] = lambda: factory

            with TestClient(app) as client:
                assert client.get("/health").status_code == 200
                # Protected routes must reject unauthenticated requests
                assert client.get("/meta").status_code == 401

                # Log in first
                r_login = client.post(
                    "/auth/login",
                    json={"email": "smoke-owner@finpilot.local", "password": "SmokeOwnerPass1!"},
                )
                assert r_login.status_code == 200, r_login.text
                token = r_login.json()["access_token"]
                client.headers.update({"Authorization": f"Bearer {token}"})

                meta = client.get("/meta").json()
                assert meta["as_of_date"] == "2026-08-15"
                assert meta["first_name"] == "Arjun"
                assert client.get("/overview").status_code == 200

                # 1. Upload bill (scoped under uploads/<shop_id>/) and fetch file back
                r_up = client.post(
                    "/bills/upload",
                    files={"file": ("smoke_bill.png", _png_bytes(), "image/png")},
                )
                assert r_up.status_code == 201, r_up.text
                uploaded_bill = r_up.json()["bill"]
                uploaded_id = uploaded_bill["bill_id"]
                assert uploaded_bill["source_file"].startswith(f"uploads/{demo_shop_id}/")
                r_file = client.get(f"/bills/{uploaded_id}/file")
                assert r_file.status_code == 200
                assert r_file.headers["content-type"].startswith("image/png")

                # 2. Investigate
                r_inv = client.post("/investigate")
                assert r_inv.status_code == 200, r_inv.text
                total_findings = r_inv.json()["total_findings"]
                assert total_findings >= 104

                # 3. Approve a finding
                findings = client.get("/findings?limit=5").json()["items"]
                assert findings, "Expected findings after /investigate"
                fid = findings[0]["id"]
                r_dec_f = client.post(f"/findings/{fid}/decision", json={"decision": "approve"})
                assert r_dec_f.status_code == 200, r_dec_f.text
                assert r_dec_f.json()["status"] == "approved"

                # 4. Ask GST question
                r_ask = client.post(
                    "/ask",
                    json={"question": "Within how many days must a buyer pay to keep ITC?"},
                )
                assert r_ask.status_code == 200, r_ask.text
                ask_body = r_ask.json()
                assert ask_body["route"] == "gst"
                assert ask_body["status"] == "pending_approval"
                assert len(ask_body["citations"]) == 1

                # 5. Approve report
                r_dec_r = client.post(
                    "/decide",
                    json={"thread_id": ask_body["thread_id"], "decision": "approve"},
                )
                assert r_dec_r.status_code == 200, r_dec_r.text
                assert r_dec_r.json()["status"] == "approved"

                # 6. Verify history
                runs = client.get("/runs").json()["items"]
                assert any(
                    r["thread_id"] == ask_body["thread_id"] and r["status"] == "approved"
                    for r in runs
                )

                print(
                    f"SMOKE E2E PASS: uploaded={uploaded_id}, findings={total_findings}, "
                    f"approved_finding=#{fid}, approved_thread={ask_body['thread_id']}"
                )
    finally:
        engine.dispose()
        if prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db_url
        get_settings.cache_clear()


if __name__ == "__main__":
    run_smoke_e2e()
