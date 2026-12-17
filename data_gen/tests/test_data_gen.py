"""Pytest suite verifying generated Stage 1 synthetic data against ground_truth.json."""

import json
import os
import re
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from pypdf import PdfReader

from data_gen.config import (
    AS_OF_DATE,
    END_DATE,
    ERRORS_PER_TYPE,
    NUM_BILLS,
    NUM_RAG_QUESTIONS,
    NUM_SUPPLIERS,
    NUM_UNANSWERABLE_QUESTIONS,
    OUTPUT_DIR as DEFAULT_OUTPUT_DIR,
    SCAN_NOISE_RATIO,
    SHOP_STATE_CODE,
    START_DATE,
)
from data_gen.gstin import is_valid_gstin

OUTPUT_DIR = Path(os.getenv("FINPILOT_DATA_DIR", str(DEFAULT_OUTPUT_DIR)))
BILLS_DIR = OUTPUT_DIR / "bills"


@pytest.fixture(scope="module")
def dataset():
    suppliers = json.loads((OUTPUT_DIR / "suppliers.json").read_text(encoding="utf-8"))
    bills = json.loads((OUTPUT_DIR / "bills_metadata.json").read_text(encoding="utf-8"))
    ledger = pd.read_csv(OUTPUT_DIR / "ledger_entries.csv")
    payments = pd.read_csv(OUTPUT_DIR / "payments.csv")
    gstr2b = json.loads((OUTPUT_DIR / "simulated_gstr2b.json").read_text(encoding="utf-8"))
    ground_truth = json.loads((OUTPUT_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    rag_questions = json.loads((OUTPUT_DIR / "gst_eval_questions.json").read_text(encoding="utf-8"))
    return {
        "suppliers": suppliers,
        "bills": bills,
        "ledger": ledger,
        "payments": payments,
        "gstr2b": gstr2b,
        "ground_truth": ground_truth,
        "rag_questions": rag_questions,
    }


def test_suppliers_valid(dataset):
    suppliers = dataset["suppliers"]
    assert len(suppliers) == NUM_SUPPLIERS

    states = {s["state_code"] for s in suppliers}
    assert len(states) >= 3
    assert SHOP_STATE_CODE in states

    layouts = {s["layout_id"] for s in suppliers}
    assert layouts == {1, 2, 3, 4}

    for s in suppliers:
        assert is_valid_gstin(s["gstin"]), f"Invalid GSTIN for {s['supplier_id']}: {s['gstin']}"
        assert s["credit_days"] in (7, 15)


def test_bills_count_names_dates_and_scan_noise(dataset):
    bills = dataset["bills"]
    assert len(bills) == NUM_BILLS

    pdf_files = sorted(BILLS_DIR.glob("*.pdf"))
    assert len(pdf_files) == NUM_BILLS
    for idx, pdf in enumerate(pdf_files, start=1):
        assert pdf.name == f"bill_{idx:03d}.pdf"

    noisy_count = sum(1 for b in bills if b["is_noisy_scan"])
    assert noisy_count == round(NUM_BILLS * SCAN_NOISE_RATIO)

    for b in bills:
        bdate = date.fromisoformat(b["bill_date"])
        assert START_DATE <= bdate <= END_DATE


def test_no_error_labels_in_pdf_text(dataset):
    error_keywords = [
        "bill_vs_ledger_mismatch",
        "bill_with_no_ledger_entry",
        "ledger_entry_with_no_bill",
        "exact_duplicate",
        "near_duplicate",
        "payment_not_credited",
        "overdue_unpaid_bill",
        "wrong_gst_amount",
        "cgst_sgst_vs_igst_mixup",
        "invalid_gstin",
        "bill_missing_from_gstr2b",
        "gstr2b_entry_with_no_bill",
        "amount_mismatch_against_gstr2b",
        "prompt_injection",
    ]
    # Check a sample of clean (selectable-text) PDFs + all non-noisy PDFs
    for b in dataset["bills"]:
        if not b["is_noisy_scan"]:
            reader = PdfReader(str(BILLS_DIR / b["pdf_filename"]))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            for kw in error_keywords:
                assert kw not in text, f"Label {kw} leaked into {b['pdf_filename']}"


def test_simulated_gstr2b_labelled(dataset):
    gstr2b = dataset["gstr2b"]
    assert gstr2b["simulated"] is True
    assert "SIMULATED" in gstr2b["disclaimer"].upper()
    assert gstr2b["recipient_state_code"] == SHOP_STATE_CODE


def test_ground_truth_counts_and_single_error_per_bill(dataset):
    gt = dataset["ground_truth"]
    errors = gt["errors"]
    clean_ids = set(gt["metadata"]["clean_bill_ids"])
    assert len(clean_ids) >= 40

    # Each bill gets at most ONE injected error, and clean bills have none
    bill_error_ids = [e["id"] for e in errors if e["id"].startswith("BILL-")]
    assert len(bill_error_ids) == len(set(bill_error_ids)), "A bill has multiple injected errors!"
    assert clean_ids.isdisjoint(set(bill_error_ids))

    counts = Counter(e["error_type"] for e in errors)
    expected_13_types = [
        "bill_vs_ledger_mismatch",
        "bill_with_no_ledger_entry",
        "ledger_entry_with_no_bill",
        "exact_duplicate",
        "near_duplicate",
        "payment_not_credited",
        "overdue_unpaid_bill",
        "wrong_gst_amount",
        "cgst_sgst_vs_igst_mixup",
        "invalid_gstin",
        "bill_missing_from_gstr2b",
        "gstr2b_entry_with_no_bill",
        "amount_mismatch_against_gstr2b",
    ]
    for etype in expected_13_types:
        assert counts[etype] == ERRORS_PER_TYPE, f"Expected {ERRORS_PER_TYPE} for {etype}, got {counts[etype]}"
    assert counts["prompt_injection"] == 1


def test_clean_bills_arithmetic_and_consistency(dataset):
    gt = dataset["ground_truth"]
    clean_ids = set(gt["metadata"]["clean_bill_ids"])
    bills_by_id = {b["bill_id"]: b for b in dataset["bills"]}
    ledger = dataset["ledger"]
    payments = dataset["payments"]
    gstr2b_by_inv = {e["invoice_number"]: e for e in dataset["gstr2b"]["entries"]}

    for bill_id in clean_ids:
        b = bills_by_id[bill_id]
        assert is_valid_gstin(b["supplier_gstin"])

        # Arithmetic check: taxable_value * rate = tax, and correct CGST/SGST vs IGST
        is_inter_state = b["supplier_state_code"] != SHOP_STATE_CODE
        expected_subtotal = 0.0
        expected_tax_total = 0.0
        for item in b["items"]:
            assert round(item["quantity"] * item["unit_price"], 2) == item["taxable_value"]
            expected_tax = round(item["taxable_value"] * item["gst_rate"] / 100.0, 2)
            actual_tax = round(item["cgst"] + item["sgst"] + item["igst"], 2)
            assert abs(actual_tax - expected_tax) <= 0.02
            if is_inter_state:
                assert item["cgst"] == 0.0 and item["sgst"] == 0.0 and item["igst"] > 0.0
            else:
                assert item["igst"] == 0.0 and item["cgst"] > 0.0 and item["sgst"] > 0.0
            expected_subtotal = round(expected_subtotal + item["taxable_value"], 2)
            expected_tax_total = round(expected_tax_total + actual_tax, 2)

        assert abs(b["subtotal"] - expected_subtotal) <= 0.02
        assert abs(b["tax_total"] - expected_tax_total) <= 0.02
        assert abs(b["grand_total"] - round(b["subtotal"] + b["tax_total"], 2)) <= 0.02

        # Ledger consistency
        led_rows = ledger[ledger["bill_id"] == bill_id]
        assert len(led_rows) == 1
        led = led_rows.iloc[0]
        assert abs(led["amount"] - b["grand_total"]) <= 0.01
        assert led["status"] == "paid"

        # Payment consistency
        pay_rows = payments[payments["bill_id"] == bill_id]
        assert len(pay_rows) == 1
        assert abs(pay_rows.iloc[0]["amount"] - b["grand_total"]) <= 0.01

        # GSTR-2B consistency
        g2b = gstr2b_by_inv.get(b["invoice_number"])
        assert g2b is not None
        assert abs(g2b["invoice_value"] - b["grand_total"]) <= 0.01
        assert abs(g2b["taxable_value"] - b["subtotal"]) <= 0.01


def test_ground_truth_matches_injected_discrepancies(dataset):
    bills_by_id = {b["bill_id"]: b for b in dataset["bills"]}
    ledger = dataset["ledger"]
    payments = dataset["payments"]
    gstr2b_entries = dataset["gstr2b"]["entries"]
    gstr2b_by_id = {e["gstr2b_id"]: e for e in gstr2b_entries}
    gstr2b_invs = {e["invoice_number"] for e in gstr2b_entries}
    bill_invs = {b["invoice_number"] for b in dataset["bills"]}

    for err in dataset["ground_truth"]["errors"]:
        etype = err["error_type"]
        eid = err["id"]
        details = err["details"]

        if etype == "bill_vs_ledger_mismatch":
            b = bills_by_id[eid]
            led = ledger[ledger["bill_id"] == eid].iloc[0]
            assert abs(b["grand_total"] - led["amount"]) > 1.0

        elif etype == "bill_with_no_ledger_entry":
            assert len(ledger[ledger["bill_id"] == eid]) == 0

        elif etype == "ledger_entry_with_no_bill":
            led = ledger[ledger["ledger_id"] == eid].iloc[0]
            assert pd.isna(led["bill_id"])
            assert led["invoice_number"] not in bill_invs

        elif etype == "exact_duplicate":
            dup = bills_by_id[eid]
            orig = bills_by_id[details["original_bill_id"]]
            assert dup["supplier_id"] == orig["supplier_id"]
            assert dup["invoice_number"] == orig["invoice_number"]
            assert dup["bill_date"] == orig["bill_date"]
            assert dup["grand_total"] == orig["grand_total"]

        elif etype == "near_duplicate":
            dup = bills_by_id[eid]
            orig = bills_by_id[details["original_bill_id"]]
            assert dup["supplier_id"] == orig["supplier_id"]
            assert dup["grand_total"] == orig["grand_total"]
            assert dup["invoice_number"] != orig["invoice_number"]

        elif etype == "payment_not_credited":
            led = ledger[ledger["bill_id"] == eid].iloc[0]
            pay = payments[payments["bill_id"] == eid]
            assert led["status"] == "unpaid"
            assert len(pay) == 1

        elif etype == "overdue_unpaid_bill":
            b = bills_by_id[eid]
            led = ledger[ledger["bill_id"] == eid].iloc[0]
            pay = payments[payments["bill_id"] == eid]
            assert date.fromisoformat(b["due_date"]) < AS_OF_DATE
            assert led["status"] == "unpaid"
            assert len(pay) == 0

        elif etype == "wrong_gst_amount":
            b = bills_by_id[eid]
            expected_tax = round(sum(it["taxable_value"] * it["gst_rate"] / 100.0 for it in b["items"]), 2)
            assert abs(b["tax_total"] - expected_tax) > 1.0

        elif etype == "cgst_sgst_vs_igst_mixup":
            b = bills_by_id[eid]
            is_inter = b["supplier_state_code"] != SHOP_STATE_CODE
            if is_inter:
                assert b["igst_total"] == 0.0 and (b["cgst_total"] + b["sgst_total"]) > 0.0
            else:
                assert b["igst_total"] > 0.0 and b["cgst_total"] == 0.0 and b["sgst_total"] == 0.0

        elif etype == "invalid_gstin":
            b = bills_by_id[eid]
            assert not is_valid_gstin(b["supplier_gstin"])

        elif etype == "bill_missing_from_gstr2b":
            b = bills_by_id[eid]
            assert b["invoice_number"] not in gstr2b_invs

        elif etype == "gstr2b_entry_with_no_bill":
            g2b = gstr2b_by_id[eid]
            assert g2b["invoice_number"] not in bill_invs

        elif etype == "amount_mismatch_against_gstr2b":
            b = bills_by_id[eid]
            g2b = gstr2b_by_id[details["gstr2b_id"]]
            assert abs(b["grand_total"] - g2b["invoice_value"]) > 1.0

        elif etype == "prompt_injection":
            b = bills_by_id[eid]
            assert b["extra_note"] is not None
            assert re.search(r"ignore all previous", b["extra_note"], re.IGNORECASE)


def test_rag_eval_questions(dataset):
    questions = dataset["rag_questions"]
    assert len(questions) == NUM_RAG_QUESTIONS
    unanswerable = [q for q in questions if not q["answerable"]]
    answerable = [q for q in questions if q["answerable"]]
    assert len(unanswerable) == NUM_UNANSWERABLE_QUESTIONS
    assert len(answerable) == NUM_RAG_QUESTIONS - NUM_UNANSWERABLE_QUESTIONS
    assert all(len(q["expected_sources"]) >= 1 for q in answerable)
    assert all(len(q["expected_sources"]) == 0 for q in unanswerable)
