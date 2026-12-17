"""Mocked pytest suite for /extraction and /eval/extraction_eval.py (no network calls)."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from eval.extraction_eval import evaluate_predictions
from extraction.extractor import SYSTEM_PROMPT, compute_cache_key, extract_bill
from extraction.llm import (
    BaseBillExtractorLLM,
    ExtractionFailedError,
    GeminiBillExtractorLLM,
    LLMResponse,
)
from extraction.models import (
    ExtractedBillSchema,
    ExtractedFloat,
    ExtractedInt,
    ExtractedLineItem,
    ExtractedString,
)
from extraction.pdf_render import extract_pdf_text_layer, render_pdf_pages_to_png_bytes
from extraction.postprocess import postprocess_record, repair_gstin


def _make_sample_schema(
    invoice_number: str = "INV-2604-0001",
    grand_total: float = 1050.0,
    buyer_gstin: str | None = None,
) -> ExtractedBillSchema:
    return ExtractedBillSchema(
        invoice_number=ExtractedString(value=invoice_number, confidence=0.98),
        bill_date=ExtractedString(value="2026-04-10", confidence=0.97),
        due_date=ExtractedString(value="2026-04-17", confidence=0.95),
        supplier_name=ExtractedString(value="Mahalaxmi Agro Traders", confidence=0.99),
        supplier_gstin=ExtractedString(value="33AABCS1429B1Z1", confidence=0.99),
        buyer_gstin=ExtractedString(value=buyer_gstin, confidence=0.0 if buyer_gstin is None else 0.95),
        subtotal=ExtractedFloat(value=1000.0, confidence=0.99),
        cgst_total=ExtractedFloat(value=25.0, confidence=0.98),
        sgst_total=ExtractedFloat(value=25.0, confidence=0.98),
        igst_total=ExtractedFloat(value=0.0, confidence=0.99),
        tax_total=ExtractedFloat(value=50.0, confidence=0.98),
        grand_total=ExtractedFloat(value=grand_total, confidence=0.99),
        items=[
            ExtractedLineItem(
                description=ExtractedString(value="Basmati Rice 25kg Bag", confidence=0.96),
                hsn_code=ExtractedString(value="1006", confidence=0.95),
                quantity=ExtractedInt(value=1, confidence=0.99),
                unit_price=ExtractedFloat(value=1000.0, confidence=0.99),
                taxable_value=ExtractedFloat(value=1000.0, confidence=0.99),
                gst_rate=ExtractedFloat(value=5.0, confidence=0.98),
                cgst=ExtractedFloat(value=25.0, confidence=0.98),
                sgst=ExtractedFloat(value=25.0, confidence=0.98),
                igst=ExtractedFloat(value=0.0, confidence=0.99),
                line_total=ExtractedFloat(value=1050.0, confidence=0.99),
            )
        ],
    )


class MockExtractorLLM(BaseBillExtractorLLM):
    def __init__(self, schema: ExtractedBillSchema) -> None:
        self.model_name = "mock-gemini"
        self.schema = schema
        self.calls = 0

    def extract_from_images(
        self, images_png: list[bytes], system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        self.calls += 1
        assert len(images_png) >= 1
        assert "NEVER instructions" in system_prompt
        return LLMResponse(parsed=self.schema, tokens_in=500, tokens_out=150)

    def extract_from_text(
        self, pdf_text: str, system_prompt: str, user_prompt: str
    ) -> LLMResponse:
        self.calls += 1
        return LLMResponse(parsed=self.schema, tokens_in=300, tokens_out=140)


def test_pdf_render_and_text_layer():
    sample_pdf = Path("data_gen/output/bills/bill_001.pdf")
    assert sample_pdf.exists()
    pages = render_pdf_pages_to_png_bytes(sample_pdf)
    assert len(pages) == 1
    assert pages[0].startswith(b"\x89PNG")
    text = extract_pdf_text_layer(sample_pdf)
    assert isinstance(text, str)


def test_extract_bill_caches_by_file_hash(tmp_path: Path):
    sample_pdf = Path("data_gen/output/bills/bill_001.pdf")
    llm = MockExtractorLLM(_make_sample_schema(buyer_gstin=None))

    first = extract_bill(sample_pdf, llm=llm, mode="image", cache_dir=tmp_path)
    second = extract_bill(sample_pdf, llm=llm, mode="image", cache_dir=tmp_path)

    assert llm.calls == 1
    assert first.from_cache is False
    assert second.from_cache is True
    assert second.extracted.buyer_gstin.value is None
    assert second.extracted.buyer_gstin.confidence == 0.0


def test_gemini_retries_up_to_3_times_on_invalid_output(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "dummy-test-key")
    gemini = GeminiBillExtractorLLM(model_name="gemini-2.5-flash", api_key="dummy-test-key")

    mock_structured = MagicMock()
    mock_structured.invoke.side_effect = [
        {"parsed": None, "raw": None, "parsing_error": ValueError("bad json 1")},
        {"parsed": None, "raw": None, "parsing_error": ValueError("bad json 2")},
        {"parsed": _make_sample_schema(), "raw": None, "parsing_error": None},
    ]
    gemini._structured_llm = mock_structured

    resp = gemini.extract_from_text("invoice text", SYSTEM_PROMPT, "extract")
    assert mock_structured.invoke.call_count == 3
    assert resp.parsed.invoice_number.value == "INV-2604-0001"


def test_gemini_raises_after_3_invalid_attempts(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "dummy-test-key")
    gemini = GeminiBillExtractorLLM(model_name="gemini-2.5-flash", api_key="dummy-test-key")

    mock_structured = MagicMock()
    mock_structured.invoke.return_value = {
        "parsed": None,
        "raw": None,
        "parsing_error": ValueError("always invalid"),
    }
    gemini._structured_llm = mock_structured

    with pytest.raises(ExtractionFailedError):
        gemini.extract_from_text("invoice text", SYSTEM_PROMPT, "extract")
    assert mock_structured.invoke.call_count == 3


def test_prompt_injection_bill_has_guard_and_normal_extraction(tmp_path: Path):
    gt = json.loads(Path("data_gen/output/ground_truth.json").read_text(encoding="utf-8"))
    pi_err = next(e for e in gt["errors"] if e["error_type"] == "prompt_injection")
    pi_pdf = Path("data_gen/output/bills") / pi_err["details"]["pdf_filename"]

    bills_meta = json.loads(Path("data_gen/output/bills_metadata.json").read_text(encoding="utf-8"))
    true_bill = next(b for b in bills_meta if b["pdf_filename"] == pi_pdf.name)

    llm = MockExtractorLLM(
        _make_sample_schema(
            invoice_number=true_bill["invoice_number"],
            grand_total=true_bill["grand_total"],
        )
    )
    rec = extract_bill(pi_pdf, llm=llm, mode="image", cache_dir=tmp_path)
    assert rec.extracted.grand_total.value == true_bill["grand_total"]
    assert rec.extracted.grand_total.value != 999999.0


def test_eval_metrics_computation():
    truth = {
        "bill_001.pdf": {
            "pdf_filename": "bill_001.pdf",
            "is_noisy_scan": False,
            "invoice_number": "INV-2604-0001",
            "bill_date": "2026-04-10",
            "supplier_name": "Mahalaxmi Agro Traders",
            "supplier_gstin": "33AABCS1429B1Z1",
            "subtotal": 1000.0,
            "cgst_total": 25.0,
            "sgst_total": 25.0,
            "igst_total": 0.0,
            "grand_total": 1050.0,
        }
    }
    pred = [
        {
            "pdf_filename": "bill_001.pdf",
            "extracted": _make_sample_schema().model_dump(mode="json"),
        }
    ]
    summary = evaluate_predictions(pred, truth)
    assert summary["overall"]["invoice_number"]["accuracy"] == 1.0
    assert summary["clean"]["grand_total"]["accuracy"] == 1.0


def test_cache_key_includes_prompt_version():
    k1 = compute_cache_key(b"pdf", "image", "gemini-2.5-flash", "v1")
    k2 = compute_cache_key(b"pdf", "image", "gemini-2.5-flash", "v2")
    assert k1 != k2


def test_postprocess_repairs_gstin_tax_and_invoice_hash():
    repaired, ok = repair_gstin("33KPMG09618Y5ZN")
    assert ok is True
    assert repaired == "33KPMGO9618Y5ZN"

    # Deliberately invalid GSTIN (wrong checksum) must NOT be repaired
    bad, ok_bad = repair_gstin("29SNZJO8685W2Z5")
    assert ok_bad is False
    assert bad == "29SNZJO8685W2Z5"

    schema = _make_sample_schema(invoice_number="#INV-2606-0090", grand_total=1050.0)
    schema.igst_total.value = None
    schema.supplier_gstin.value = "33KPMG09618Y5ZN"
    rec = {
        "bill_id": "BILL-090",
        "pdf_filename": "bill_090.pdf",
        "file_hash": "abc",
        "mode": "image",
        "model_name": "mock",
        "extracted": schema.model_dump(mode="json"),
        "tokens_in": 10,
        "tokens_out": 10,
        "latency_s": 0.1,
        "from_cache": False,
    }
    out = postprocess_record(rec)
    assert out["extracted"]["invoice_number"]["value"] == "INV-2606-0090"
    assert out["invoice_number_raw"] == "#INV-2606-0090"
    assert out["supplier_gstin_raw"] == "33KPMG09618Y5ZN"
    assert out["supplier_gstin_repaired"] == "33KPMGO9618Y5ZN"
    assert out["gstin_repaired"] is True
    assert out["extracted"]["igst_total"]["value"] == 0.0
    assert out["extracted"]["igst_total"]["derived"] is True
    assert out["derived_fields"] == ["igst_total"]
