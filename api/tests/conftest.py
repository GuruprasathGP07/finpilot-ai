"""Shared fixtures for Stage 5a DB and API tests using isolated finpilot_test DB."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from api.auth.security import ensure_default_shop, hash_password
from api.db.models import Base, UserRow
from api.db.session import create_db_engine, create_session_factory, get_db
from api.main import create_app
from api.routes.uploads import get_bill_extractor_llm, get_file_storage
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

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def make_extracted_bill(
    supplier_gstin: str = "33AABCS1429B1Z1",
    gstin_conf: float = 0.99,
    invoice_number: str = "UPL-INV-001",
    bill_date: str = "2026-08-10",
    supplier_name: str = "Test Local Supplier",
    subtotal: float = 1000.0,
    cgst: float = 90.0,
    sgst: float = 90.0,
    igst: float = 0.0,
) -> ExtractedBillSchema:
    tax_total = round(cgst + sgst + igst, 2)
    grand_total = round(subtotal + tax_total, 2)
    return ExtractedBillSchema(
        invoice_number=ExtractedString(value=invoice_number, confidence=0.99),
        bill_date=ExtractedString(value=bill_date, confidence=0.99),
        due_date=ExtractedString(value="2026-08-25", confidence=0.98),
        supplier_name=ExtractedString(value=supplier_name, confidence=0.99),
        supplier_gstin=ExtractedString(value=supplier_gstin, confidence=gstin_conf),
        buyer_gstin=ExtractedString(value="33AABCS1429B1Z1", confidence=0.99),
        subtotal=ExtractedFloat(value=subtotal, confidence=0.99),
        cgst_total=ExtractedFloat(value=cgst, confidence=0.99),
        sgst_total=ExtractedFloat(value=sgst, confidence=0.99),
        igst_total=ExtractedFloat(value=igst, confidence=0.99),
        tax_total=ExtractedFloat(value=tax_total, confidence=0.99),
        grand_total=ExtractedFloat(value=grand_total, confidence=0.99),
        items=[
            ExtractedLineItem(
                description=ExtractedString(value="Test Item", confidence=0.99),
                hsn_code=ExtractedString(value="1512", confidence=0.95),
                quantity=ExtractedInt(value=1, confidence=0.99),
                unit_price=ExtractedFloat(value=subtotal, confidence=0.99),
                taxable_value=ExtractedFloat(value=subtotal, confidence=0.99),
                gst_rate=ExtractedFloat(value=18.0, confidence=0.99),
                cgst=ExtractedFloat(value=cgst, confidence=0.99),
                sgst=ExtractedFloat(value=sgst, confidence=0.99),
                igst=ExtractedFloat(value=igst, confidence=0.99),
                line_total=ExtractedFloat(value=grand_total, confidence=0.99),
            )
        ],
    )


class FakeBillExtractorLLM(BaseBillExtractorLLM):
    """Offline mock extractor returning a configured ExtractedBillSchema."""

    def __init__(self, parsed: ExtractedBillSchema | None = None) -> None:
        self.model_name = "mock-gemini-2.5-flash"
        self.parsed = parsed or make_extracted_bill()
        self.calls = 0

    def extract_from_images(
        self, images_png: list[bytes], system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        self.calls += 1
        return LLMResponse(parsed=self.parsed, tokens_in=100, tokens_out=150)

    def extract_from_text(
        self, pdf_text: str, system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        self.calls += 1
        return LLMResponse(parsed=self.parsed, tokens_in=80, tokens_out=120)


@pytest.fixture(scope="session")
def test_db_url() -> str:
    settings = get_settings()
    dev_url = make_url(settings.database_url)
    tst_url = make_url(settings.test_database_url)
    assert tst_url.database and "test" in tst_url.database.lower(), (
        f"TEST_DATABASE_URL must point to a test database, got {tst_url.database!r}"
    )
    assert tst_url.database != dev_url.database, (
        "TEST_DATABASE_URL must be distinct from DATABASE_URL"
    )
    ensure_test_database(settings.test_database_url)

    alembic_cfg = Config(str(REPO_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.test_database_url)
    command.upgrade(alembic_cfg, "head")
    return settings.test_database_url


@pytest.fixture(scope="session")
def test_engine(test_db_url: str) -> Generator[Engine, None, None]:
    engine = create_db_engine(test_db_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(test_engine: Engine) -> Generator[Session, None, None]:
    table_names = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
    with test_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))

    factory: sessionmaker[Session] = create_session_factory(test_engine)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def fake_llm() -> FakeBillExtractorLLM:
    return FakeBillExtractorLLM()


@pytest.fixture()
def client(
    db_session: Session,
    fake_llm: FakeBillExtractorLLM,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    settings = get_settings()
    cache_dir = tmp_path / "cache"
    uploads_dir = tmp_path / "uploads"
    patched_settings = settings.model_copy(
        update={"uploads_dir": uploads_dir, "extraction_cache_dir": cache_dir}
    )
    monkeypatch.setattr("api.routes.uploads.get_settings", lambda: patched_settings)

    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_storage() -> LocalFileStorage:
        return LocalFileStorage(uploads_dir)

    def _override_llm() -> BaseBillExtractorLLM:
        return fake_llm

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_file_storage] = _override_storage
    app.dependency_overrides[get_bill_extractor_llm] = _override_llm

    with TestClient(app) as test_client:
        shop = ensure_default_shop(db_session)
        owner = UserRow(
            email="owner@finpilot.local",
            password_hash=hash_password("OwnerPass123!"),
            full_name="Ramesh Kumar",
            role="owner",
            shop_id=shop.id,
            must_change_password=False,
            is_active=True,
        )
        db_session.add(owner)
        db_session.commit()

        login_resp = test_client.post(
            "/auth/login",
            json={"email": "owner@finpilot.local", "password": "OwnerPass123!"},
        )
        assert login_resp.status_code == 200, login_resp.text
        token = login_resp.json()["access_token"]
        test_client.headers.update({"Authorization": f"Bearer {token}"})
        yield test_client
