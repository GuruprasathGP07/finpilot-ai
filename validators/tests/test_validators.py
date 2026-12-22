"""Unit tests for Stage 3 deterministic validators and queries (including edge cases)."""

from datetime import date

import pytest

from data_gen.gstin import generate_gstin
from data_gen.models import GSTR2BEntry, LedgerEntry, Payment, Supplier
from validators.checks import (
    check_amount_mismatch_against_gstr2b,
    check_bill_missing_from_gstr2b,
    check_bill_vs_ledger_mismatch,
    check_bill_with_no_ledger_entry,
    check_exact_duplicates,
    check_gstr2b_entry_with_no_bill,
    check_invalid_gstin,
    check_ledger_entry_with_no_bill,
    check_near_duplicates,
    check_overdue_unpaid_bills,
    check_payment_not_credited,
    check_tax_type_mixup,
    check_wrong_gst_amount,
    is_valid_gstin,
    run_all_validators,
)
from validators.loader import normalize_bill_record
from validators.models import NormalizedBill, NormalizedLineItem, ValidatorConfig
from validators.queries import get_due_this_week, get_supplier_balances

import random


def _make_supplier(sup_id: str = "SUP-01", state_code: str = "33", credit_days: int = 7) -> Supplier:
    rng = random.Random(100 + int(sup_id.split("-")[1]))
    gstin = generate_gstin(state_code, rng)
    return Supplier(
        supplier_id=sup_id,
        name=f"Supplier {sup_id}",
        gstin=gstin,
        state_code=state_code,
        state_name="Tamil Nadu" if state_code == "33" else "Maharashtra",
        credit_days=credit_days,  # type: ignore[arg-type]
        address="Test Address",
        layout_id=1,
    )


def _make_bill(
    bill_id: str = "BILL-001",
    invoice_number: str = "INV-2607-0001",
    bill_date: date = date(2026, 7, 1),
    supplier: Supplier | None = None,
    subtotal: float = 1000.0,
    gst_rate: float = 18.0,
    cgst: float | None = None,
    sgst: float | None = None,
    igst: float | None = None,
    tax_total: float | None = None,
    grand_total: float | None = None,
) -> NormalizedBill:
    sup = supplier or _make_supplier()
    exp_tax = round(subtotal * gst_rate / 100.0, 2)
    if cgst is None and sgst is None and igst is None:
        if sup.state_code == "33":
            cgst, sgst, igst = round(exp_tax / 2, 2), round(exp_tax / 2, 2), 0.0
        else:
            cgst, sgst, igst = 0.0, 0.0, exp_tax
    actual_tax = tax_total if tax_total is not None else round((cgst or 0.0) + (sgst or 0.0) + (igst or 0.0), 2)
    actual_grand = grand_total if grand_total is not None else round(subtotal + actual_tax, 2)
    return NormalizedBill(
        bill_id=bill_id,
        invoice_number=invoice_number,
        bill_date=bill_date,
        due_date=date(2026, 7, 8),
        supplier_id=sup.supplier_id,
        supplier_name=sup.name,
        supplier_gstin=sup.gstin,
        supplier_state_code=sup.state_code,
        items=[
            NormalizedLineItem(
                description="Item A",
                hsn_code="1006",
                quantity=1,
                unit_price=subtotal,
                taxable_value=subtotal,
                gst_rate=gst_rate,
                cgst=cgst,
                sgst=sgst,
                igst=igst,
                line_total=actual_grand,
            )
        ],
        subtotal=subtotal,
        cgst_total=cgst,
        sgst_total=sgst,
        igst_total=igst,
        tax_total=actual_tax,
        grand_total=actual_grand,
    )


def test_exact_and_near_duplicates():
    sup = _make_supplier()
    b1 = _make_bill("BILL-001", "INV-2607-0001", date(2026, 7, 1), sup)
    b2 = _make_bill("BILL-002", " #inv-2607-0001 ", date(2026, 7, 1), sup)
    b3 = _make_bill("BILL-003", "INV-2607-0001-A", date(2026, 7, 4), sup)
    b4 = _make_bill("BILL-004", "INV-2607-0001-B", date(2026, 7, 20), sup)  # outside 7-day window

    exact = check_exact_duplicates([b1, b2, b3, b4])
    assert len(exact) == 1
    assert exact[0].record_ids == ["BILL-001", "BILL-002"]

    near = check_near_duplicates([b1, b2, b3, b4])
    pair_sets = {frozenset(f.record_ids) for f in near}
    assert frozenset(["BILL-001", "BILL-003"]) in pair_sets
    assert frozenset(["BILL-001", "BILL-004"]) not in pair_sets


def test_ledger_reconciliation_and_fallback_matching():
    sup = _make_supplier()
    b1 = _make_bill("BILL-001", "INV-2607-0001", date(2026, 7, 1), sup, grand_total=1180.0)
    b2 = _make_bill("BILL-002", "INV-2607-0002", date(2026, 7, 2), sup, grand_total=1180.0)
    b3 = _make_bill("BILL-003", "INV-9988-0333", date(2026, 7, 3), sup, grand_total=2500.0)

    ledgers = [
        # Matched by fallback (bill_id=None) with amount mismatch > 1.0
        LedgerEntry(
            ledger_id="LED-0001",
            bill_id=None,
            invoice_number="INV-2607-0001",
            supplier_id=sup.supplier_id,
            entry_date=date(2026, 7, 1),
            due_date=date(2026, 7, 8),
            amount=1200.0,
            paid_amount=0.0,
            status="unpaid",
        ),
        # Matched within rounding tolerance (diff = 0.50 <= 1.0)
        LedgerEntry(
            ledger_id="LED-0002",
            bill_id="BILL-002",
            invoice_number="INV-2607-0002",
            supplier_id=sup.supplier_id,
            entry_date=date(2026, 7, 2),
            due_date=date(2026, 7, 9),
            amount=1180.50,
            paid_amount=1180.50,
            status="paid",
        ),
        # Orphan ledger entry
        LedgerEntry(
            ledger_id="LED-0099",
            bill_id="BILL-999",
            invoice_number="INV-2607-0999",
            supplier_id=sup.supplier_id,
            entry_date=date(2026, 7, 5),
            due_date=date(2026, 7, 12),
            amount=500.0,
            paid_amount=0.0,
            status="unpaid",
        ),
    ]

    mismatches = check_bill_vs_ledger_mismatch([b1, b2, b3], ledgers)
    assert [f.record_ids for f in mismatches] == [["BILL-001", "LED-0001"]]

    no_led = check_bill_with_no_ledger_entry([b1, b2, b3], ledgers)
    assert [f.record_ids for f in no_led] == [["BILL-003"]]

    no_bill = check_ledger_entry_with_no_bill([b1, b2, b3], ledgers)
    assert [f.record_ids for f in no_bill] == [["LED-0099"]]


def test_payment_not_credited():
    ledgers = [
        LedgerEntry(
            ledger_id="LED-0001",
            bill_id="BILL-001",
            invoice_number="INV-1",
            supplier_id="SUP-01",
            entry_date=date(2026, 7, 1),
            due_date=date(2026, 7, 8),
            amount=1000.0,
            paid_amount=0.0,
            status="unpaid",
        ),
        LedgerEntry(
            ledger_id="LED-0002",
            bill_id="BILL-002",
            invoice_number="INV-2",
            supplier_id="SUP-01",
            entry_date=date(2026, 7, 1),
            due_date=date(2026, 7, 8),
            amount=1000.0,
            paid_amount=1000.0,
            status="paid",
        ),
    ]
    payments = [
        Payment(
            payment_id="PAY-0001",
            bill_id="BILL-001",
            supplier_id="SUP-01",
            payment_date=date(2026, 7, 5),
            amount=1000.0,
            mode="UPI",
            reference="UTR1",
        ),
        Payment(
            payment_id="PAY-0002",
            bill_id="BILL-002",
            supplier_id="SUP-01",
            payment_date=date(2026, 7, 5),
            amount=1000.0,
            mode="NEFT",
            reference="UTR2",
        ),
    ]
    findings = check_payment_not_credited(ledgers, payments)
    assert len(findings) == 1
    assert "PAY-0001" in findings[0].record_ids
    assert "LED-0001" in findings[0].record_ids


def test_overdue_unpaid_boundary_dates():
    sup = _make_supplier(credit_days=7)
    cfg = ValidatorConfig(as_of_date=date(2026, 8, 15))
    # bill_date 2026-08-07 + 7 = 2026-08-14 (< 2026-08-15 -> overdue)
    b_overdue = _make_bill("BILL-001", "INV-1", date(2026, 8, 7), sup)
    # bill_date 2026-08-08 + 7 = 2026-08-15 (== 2026-08-15 -> NOT overdue)
    b_on_boundary = _make_bill("BILL-002", "INV-2", date(2026, 8, 8), sup)

    ledgers = [
        LedgerEntry(
            ledger_id="LED-1",
            bill_id="BILL-001",
            invoice_number="INV-1",
            supplier_id=sup.supplier_id,
            entry_date=date(2026, 8, 7),
            due_date=date(2026, 8, 14),
            amount=1180.0,
            paid_amount=0.0,
            status="unpaid",
        ),
        LedgerEntry(
            ledger_id="LED-2",
            bill_id="BILL-002",
            invoice_number="INV-2",
            supplier_id=sup.supplier_id,
            entry_date=date(2026, 8, 8),
            due_date=date(2026, 8, 15),
            amount=1180.0,
            paid_amount=0.0,
            status="unpaid",
        ),
    ]
    findings = check_overdue_unpaid_bills([b_overdue, b_on_boundary], ledgers, [], [sup], cfg)
    assert [f.record_ids for f in findings] == [["BILL-001", "LED-1"]]


def test_wrong_gst_amount_rounding_tolerance_and_missing_fields():
    sup = _make_supplier()
    # Expected tax = 180.0. 180.90 is within 1.0 tolerance; 181.50 is outside.
    b_ok = _make_bill("BILL-OK", "INV-1", date(2026, 7, 1), sup, subtotal=1000.0, gst_rate=18.0, tax_total=180.90)
    b_bad = _make_bill("BILL-BAD", "INV-2", date(2026, 7, 1), sup, subtotal=1000.0, gst_rate=18.0, tax_total=181.50)
    # Missing gst_rate on line item, but tax_total matches cgst+sgst
    b_missing_rate = NormalizedBill(
        bill_id="BILL-NORATE",
        invoice_number="INV-3",
        supplier_id=sup.supplier_id,
        supplier_name=sup.name,
        supplier_gstin=sup.gstin,
        items=[NormalizedLineItem(description="X", taxable_value=1000.0, gst_rate=None)],
        subtotal=1000.0,
        cgst_total=90.0,
        sgst_total=90.0,
        igst_total=0.0,
        tax_total=180.0,
        grand_total=1180.0,
    )
    findings = check_wrong_gst_amount([b_ok, b_bad, b_missing_rate])
    assert [f.record_ids for f in findings] == [["BILL-BAD"]]


def test_tax_type_mixup_and_null_zero_extraction():
    sup_tn = _make_supplier("SUP-01", state_code="33")  # same as shop
    sup_mh = _make_supplier("SUP-02", state_code="27")  # inter-state

    # TN supplier charging IGST -> mixup
    b_tn_bad = _make_bill("BILL-1", "INV-1", date(2026, 7, 1), sup_tn, cgst=0.0, sgst=0.0, igst=180.0, tax_total=180.0)
    # MH supplier with extracted null cgst/sgst and valid igst -> NOT a mixup
    b_mh_null_ok = normalize_bill_record(
        {
            "bill_id": "BILL-2",
            "extracted": {
                "invoice_number": {"value": "INV-2", "confidence": 1.0},
                "bill_date": {"value": "2026-07-01", "confidence": 1.0},
                "supplier_name": {"value": sup_mh.name, "confidence": 1.0},
                "supplier_gstin": {"value": sup_mh.gstin, "confidence": 1.0},
                "subtotal": {"value": 1000.0, "confidence": 1.0},
                "cgst_total": {"value": None, "confidence": 0.0},
                "sgst_total": {"value": None, "confidence": 0.0},
                "igst_total": {"value": 180.0, "confidence": 1.0},
                "tax_total": {"value": 180.0, "confidence": 1.0},
                "grand_total": {"value": 1180.0, "confidence": 1.0},
                "items": [],
            },
        },
        suppliers=[sup_tn, sup_mh],
    )
    findings = check_tax_type_mixup([b_tn_bad, b_mh_null_ok], [sup_tn, sup_mh])
    assert [f.record_ids for f in findings] == [["BILL-1"]]


def test_invalid_gstin_format_and_checksum():
    sup = _make_supplier()
    valid_g = sup.gstin
    bad_char = "0" if valid_g[-1] != "0" else "1"
    bad_checksum_g = valid_g[:-1] + bad_char

    assert is_valid_gstin(valid_g)[0] is True
    assert is_valid_gstin(bad_checksum_g)[0] is False
    assert is_valid_gstin("INVALID")[0] is False
    assert is_valid_gstin("")[0] is False

    b_ok = _make_bill("BILL-1", "INV-1", date(2026, 7, 1), sup)
    b_bad = _make_bill("BILL-2", "INV-2", date(2026, 7, 1), sup)
    b_bad.supplier_gstin = bad_checksum_g
    findings = check_invalid_gstin([b_ok, b_bad])
    assert [f.record_ids for f in findings] == [["BILL-2"]]


def test_gstr2b_checks_and_corrupted_gstin_fallback():
    sup = _make_supplier()
    b_match = _make_bill("BILL-1", "INV-1", date(2026, 7, 1), sup, subtotal=1000.0, grand_total=1180.0)
    # Corrupted GSTIN on bill, but same supplier name + invoice_number in GSTR-2B
    b_bad_gstin = _make_bill("BILL-2", "INV-2", date(2026, 7, 2), sup, subtotal=1000.0, grand_total=1180.0)
    b_bad_gstin.supplier_gstin = sup.gstin[:-1] + ("0" if sup.gstin[-1] != "0" else "1")
    # Missing from GSTR-2B
    b_missing = _make_bill("BILL-3", "INV-3", date(2026, 7, 3), sup, subtotal=1000.0, grand_total=1180.0)

    g2b = [
        GSTR2BEntry(
            gstr2b_id="G2B-1",
            supplier_gstin=sup.gstin,
            supplier_name=sup.name,
            invoice_number="INV-1",
            invoice_date=date(2026, 7, 1),
            taxable_value=1000.0,
            cgst=90.0,
            sgst=90.0,
            igst=0.0,
            invoice_value=1250.0,  # mismatch
        ),
        GSTR2BEntry(
            gstr2b_id="G2B-2",
            supplier_gstin=sup.gstin,
            supplier_name=sup.name,
            invoice_number="INV-2",
            invoice_date=date(2026, 7, 2),
            taxable_value=1000.0,
            cgst=90.0,
            sgst=90.0,
            igst=0.0,
            invoice_value=1180.0,
        ),
        GSTR2BEntry(
            gstr2b_id="G2B-9",
            supplier_gstin=sup.gstin,
            supplier_name=sup.name,
            invoice_number="INV-999",
            invoice_date=date(2026, 7, 9),
            taxable_value=500.0,
            cgst=45.0,
            sgst=45.0,
            igst=0.0,
            invoice_value=590.0,
        ),
    ]

    bills = [b_match, b_bad_gstin, b_missing]
    assert [f.record_ids for f in check_bill_missing_from_gstr2b(bills, g2b)] == [["BILL-3"]]
    assert [f.record_ids for f in check_gstr2b_entry_with_no_bill(bills, g2b)] == [["G2B-9"]]
    assert [f.record_ids for f in check_amount_mismatch_against_gstr2b(bills, g2b)] == [["BILL-1", "G2B-1"]]


def test_queries_supplier_balances_and_due_this_week():
    sup = _make_supplier(credit_days=7)
    as_of = date(2026, 8, 15)
    # Due 2026-08-15 (day 0 -> in window), unpaid
    b1 = _make_bill("BILL-1", "INV-1", date(2026, 8, 8), sup, grand_total=1180.0)
    # Due 2026-08-22 (day 7 -> in window), paid
    b2 = _make_bill("BILL-2", "INV-2", date(2026, 8, 15), sup, grand_total=500.0)
    # Due 2026-08-23 (day 8 -> outside window)
    b3 = _make_bill("BILL-3", "INV-3", date(2026, 8, 16), sup, grand_total=700.0)

    ledgers = [
        LedgerEntry(
            ledger_id="L1", bill_id="BILL-1", invoice_number="INV-1", supplier_id=sup.supplier_id,
            entry_date=date(2026, 8, 8), due_date=date(2026, 8, 15), amount=1180.0, paid_amount=180.0, status="partial",
        ),
        LedgerEntry(
            ledger_id="L2", bill_id="BILL-2", invoice_number="INV-2", supplier_id=sup.supplier_id,
            entry_date=date(2026, 8, 15), due_date=date(2026, 8, 22), amount=500.0, paid_amount=500.0, status="paid",
        ),
        LedgerEntry(
            ledger_id="L3", bill_id="BILL-3", invoice_number="INV-3", supplier_id=sup.supplier_id,
            entry_date=date(2026, 8, 16), due_date=date(2026, 8, 23), amount=700.0, paid_amount=0.0, status="unpaid",
        ),
    ]

    balances = get_supplier_balances([b1, b2, b3], ledgers, [], [sup])
    assert len(balances) == 1
    assert balances[0]["total_billed"] == pytest.approx(2380.0)
    assert balances[0]["total_paid"] == pytest.approx(680.0)
    assert balances[0]["outstanding_balance"] == pytest.approx(1700.0)

    due_week = get_due_this_week([b1, b2, b3], ledgers, [], [sup], as_of_date=as_of)
    assert [d["bill_id"] for d in due_week] == ["BILL-1"]
    assert due_week[0]["remaining_due"] == pytest.approx(1000.0)
    assert due_week[0]["days_until_due"] == 0


def test_near_duplicate_sequential_invoices_not_flagged():
    sup = _make_supplier()
    # Case A: sequential invoice numbers, same supplier, 4 days apart, diff=152.47 -> NOT near duplicate
    b_a1 = _make_bill("BILL-005", "INV-2604-0005", date(2026, 4, 21), sup, grand_total=17610.49)
    b_a2 = _make_bill("BILL-065", "INV-2604-0065", date(2026, 4, 17), sup, grand_total=17762.96)
    assert check_near_duplicates([b_a1, b_a2]) == []

    # Case B: sequential invoice numbers, same supplier, 1 day apart, diff=153.45 -> NOT near duplicate
    b_b1 = _make_bill("BILL-119", "INV-2606-0119", date(2026, 6, 26), sup, grand_total=20116.27)
    b_b2 = _make_bill("BILL-139", "INV-2606-0139", date(2026, 6, 25), sup, grand_total=19962.82)
    assert check_near_duplicates([b_b1, b_b2]) == []

    # Case C: true re-entered duplicate with "/A" suffix, 1 day apart, diff=0.00 -> IS near duplicate
    b_c_dup = _make_bill("BILL-050", "INV-2604-0005/A", date(2026, 4, 22), sup, grand_total=17610.49)
    found_c = check_near_duplicates([b_a1, b_c_dup])
    assert [f.record_ids for f in found_c] == [["BILL-005", "BILL-050"]]

    # Case D: rounding boundary (diff=0.51 <= 1.0 IS flagged; diff=1.51 > 1.0 is NOT flagged)
    b_d_in = _make_bill("BILL-051", "INV-2604-0005/A", date(2026, 4, 22), sup, grand_total=17611.00)
    assert [f.record_ids for f in check_near_duplicates([b_a1, b_d_in])] == [["BILL-005", "BILL-051"]]
    b_d_out = _make_bill("BILL-052", "INV-2604-0005/A", date(2026, 4, 22), sup, grand_total=17612.00)
    assert check_near_duplicates([b_a1, b_d_out]) == []


def test_run_all_validators_smoke():
    sup = _make_supplier()
    b1 = _make_bill("BILL-1", "INV-1", date(2026, 8, 10), sup)
    led = LedgerEntry(
        ledger_id="L1", bill_id="BILL-1", invoice_number="INV-1", supplier_id=sup.supplier_id,
        entry_date=date(2026, 8, 10), due_date=date(2026, 8, 17), amount=1180.0, paid_amount=1180.0, status="paid",
    )
    g2b = GSTR2BEntry(
        gstr2b_id="G1", supplier_gstin=sup.gstin, supplier_name=sup.name,
        invoice_number="INV-1", invoice_date=date(2026, 8, 10),
        taxable_value=1000.0, cgst=90.0, sgst=90.0, igst=0.0, invoice_value=1180.0,
    )
    assert run_all_validators([b1], [led], [], [g2b], [sup]) == []
