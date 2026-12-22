"""Deterministic supplier balance and due-this-week queries."""

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from data_gen.config import AS_OF_DATE
from data_gen.models import LedgerEntry, Payment, Supplier
from validators.checks import _effective_due_date, _match_bills_and_ledger
from validators.models import NormalizedBill


def get_supplier_balances(
    bills: list[NormalizedBill],
    ledger_entries: list[LedgerEntry],
    payments: list[Payment],
    suppliers: list[Supplier],
    amount_tolerance: float = 1.0,
) -> list[dict[str, Any]]:
    """Compute total billed, total paid, and outstanding balance per supplier."""
    suppliers_by_id = {s.supplier_id: s for s in suppliers}
    matched_pairs, unmatched_bills, unmatched_ledgers = _match_bills_and_ledger(bills, ledger_entries)

    billed_by_sup: dict[str, float] = defaultdict(float)
    paid_by_sup: dict[str, float] = defaultdict(float)
    open_bills_by_sup: dict[str, list[str]] = defaultdict(list)

    payments_by_bill: dict[str, float] = defaultdict(float)
    for p in payments:
        payments_by_bill[p.bill_id] += p.amount

    for bill, led in matched_pairs:
        sup_id = bill.supplier_id or led.supplier_id
        billed = led.amount
        paid = led.paid_amount
        billed_by_sup[sup_id] += billed
        paid_by_sup[sup_id] += paid
        if led.status != "paid" and paid + amount_tolerance < billed:
            open_bills_by_sup[sup_id].append(bill.bill_id)

    for bill in unmatched_bills:
        sup_id = bill.supplier_id or "UNKNOWN"
        billed = bill.grand_total or 0.0
        paid = payments_by_bill.get(bill.bill_id, 0.0)
        billed_by_sup[sup_id] += billed
        paid_by_sup[sup_id] += paid
        if paid + amount_tolerance < billed:
            open_bills_by_sup[sup_id].append(bill.bill_id)

    for led in unmatched_ledgers:
        sup_id = led.supplier_id
        billed_by_sup[sup_id] += led.amount
        paid_by_sup[sup_id] += led.paid_amount
        if led.status != "paid" and led.paid_amount + amount_tolerance < led.amount:
            open_bills_by_sup[sup_id].append(led.ledger_id)

    all_sup_ids = sorted(set(suppliers_by_id.keys()) | set(billed_by_sup.keys()))
    results: list[dict[str, Any]] = []
    for sup_id in all_sup_ids:
        total_billed = round(billed_by_sup[sup_id], 2)
        total_paid = round(paid_by_sup[sup_id], 2)
        outstanding = round(max(0.0, total_billed - total_paid), 2)
        results.append(
            {
                "supplier_id": sup_id,
                "supplier_name": suppliers_by_id[sup_id].name if sup_id in suppliers_by_id else sup_id,
                "total_billed": total_billed,
                "total_paid": total_paid,
                "outstanding_balance": outstanding,
                "open_records": sorted(open_bills_by_sup[sup_id]),
            }
        )
    return results


def get_due_this_week(
    bills: list[NormalizedBill],
    ledger_entries: list[LedgerEntry],
    payments: list[Payment],
    suppliers: list[Supplier],
    as_of_date: date = AS_OF_DATE,
    window_days: int = 7,
    amount_tolerance: float = 1.0,
) -> list[dict[str, Any]]:
    """Return unpaid/partially paid bills due in [as_of_date, as_of_date + window_days]."""
    suppliers_by_id = {s.supplier_id: s for s in suppliers}
    matched_pairs, _, _ = _match_bills_and_ledger(bills, ledger_entries)
    ledger_by_bill_id = {b.bill_id: led for b, led in matched_pairs}

    payments_by_bill: dict[str, float] = defaultdict(float)
    for p in payments:
        payments_by_bill[p.bill_id] += p.amount

    end_date = as_of_date + timedelta(days=window_days)
    due_items: list[dict[str, Any]] = []

    for bill in bills:
        led = ledger_by_bill_id.get(bill.bill_id)
        due_date = _effective_due_date(bill, suppliers_by_id, led)
        if due_date is None or not (as_of_date <= due_date <= end_date):
            continue

        total_due = bill.grand_total if bill.grand_total is not None else (led.amount if led else 0.0)
        paid_amt = led.paid_amount if led is not None else payments_by_bill.get(bill.bill_id, 0.0)
        is_paid = (led is not None and led.status == "paid") or (
            paid_amt + amount_tolerance >= total_due
        )
        if is_paid:
            continue

        remaining = round(max(0.0, total_due - paid_amt), 2)
        due_items.append(
            {
                "bill_id": bill.bill_id,
                "invoice_number": bill.invoice_number,
                "supplier_id": bill.supplier_id,
                "supplier_name": bill.supplier_name,
                "bill_date": str(bill.bill_date),
                "due_date": str(due_date),
                "days_until_due": (due_date - as_of_date).days,
                "grand_total": round(total_due, 2),
                "paid_amount": round(paid_amt, 2),
                "remaining_due": remaining,
            }
        )

    due_items.sort(key=lambda x: (x["due_date"], x["bill_id"]))
    return due_items
