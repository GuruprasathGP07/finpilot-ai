"""Plain-Python deterministic validators for all 13 GST & reconciliation error types."""

import re
from collections import defaultdict
from datetime import date, timedelta

from rapidfuzz import fuzz

from data_gen.models import GSTR2BEntry, LedgerEntry, Payment, Supplier
from validators.models import Finding, NormalizedBill, ValidatorConfig

GSTIN_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def _norm_str(val: str | None) -> str:
    if not val:
        return ""
    return " ".join(val.strip().upper().split())


def _norm_inv(val: str | None) -> str:
    """Normalize invoice number for comparison (strip whitespace, uppercase, drop leading #)."""
    s = _norm_str(val).replace(" ", "")
    return s.lstrip("#")


def _norm_gstin(val: str | None) -> str:
    return _norm_str(val).replace(" ", "")


def compute_gstin_checksum(prefix_14: str) -> str:
    """Compute the 15th mod-36 checksum character for a 14-char GSTIN prefix."""
    total = 0
    for idx, ch in enumerate(prefix_14):
        code_point = GSTIN_CHARSET.index(ch)
        factor = 1 if idx % 2 == 0 else 2
        quotient, remainder = divmod(code_point * factor, 36)
        total += quotient + remainder
    return GSTIN_CHARSET[(36 - (total % 36)) % 36]


def is_valid_gstin(gstin: str | None) -> tuple[bool, str]:
    """Validate GSTIN format and 15th-character checksum. Returns (is_valid, reason)."""
    g = _norm_gstin(gstin)
    if not g:
        return False, "missing"
    if len(g) != 15:
        return False, f"invalid length {len(g)} (expected 15)"
    if not GSTIN_PATTERN.match(g):
        return False, "invalid GSTIN format"
    expected = compute_gstin_checksum(g[:14])
    if g[14] != expected:
        return False, f"checksum mismatch (got {g[14]!r}, expected {expected!r})"
    return True, "ok"


def _supplier_key(bill: NormalizedBill) -> str:
    if bill.supplier_id:
        return f"ID:{bill.supplier_id}"
    g = _norm_gstin(bill.supplier_gstin)
    if g:
        return f"GSTIN:{g}"
    return f"NAME:{_norm_str(bill.supplier_name)}"


def _same_supplier(a: NormalizedBill, b: NormalizedBill) -> bool:
    if a.supplier_id and b.supplier_id:
        return a.supplier_id == b.supplier_id
    ga, gb = _norm_gstin(a.supplier_gstin), _norm_gstin(b.supplier_gstin)
    if ga and gb:
        return ga == gb
    na, nb = _norm_str(a.supplier_name), _norm_str(b.supplier_name)
    return bool(na and nb and fuzz.ratio(na, nb) >= 90.0)


def check_exact_duplicates(
    bills: list[NormalizedBill],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Detect exact duplicate bills: same supplier + normalized invoice number (+ matching total)."""
    cfg = config or ValidatorConfig()
    groups: dict[tuple[str, str], list[NormalizedBill]] = defaultdict(list)
    for b in bills:
        inv = _norm_inv(b.invoice_number)
        if not inv:
            continue
        groups[(_supplier_key(b), inv)].append(b)

    findings: list[Finding] = []
    for (sup_key, inv), group in groups.items():
        if len(group) < 2:
            continue
        ordered = sorted(group, key=lambda x: x.bill_id)
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                ba, bb = ordered[i], ordered[j]
                ta, tb = ba.grand_total, bb.grand_total
                if ta is not None and tb is not None and abs(ta - tb) > cfg.amount_tolerance:
                    continue
                findings.append(
                    Finding(
                        error_type="exact_duplicate",
                        record_ids=[ba.bill_id, bb.bill_id],
                        values_compared={
                            "supplier_key": sup_key,
                            "invoice_number_a": ba.invoice_number,
                            "invoice_number_b": bb.invoice_number,
                            "grand_total_a": ta,
                            "grand_total_b": tb,
                        },
                        evidence=(
                            f"Exact duplicate: {ba.bill_id} and {bb.bill_id} share supplier "
                            f"{sup_key} and invoice {inv} (totals {ta} vs {tb})."
                        ),
                    )
                )
    return findings


def check_near_duplicates(
    bills: list[NormalizedBill],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Detect near-duplicate bills using rapidfuzz on invoice number + same supplier + date/total window."""
    cfg = config or ValidatorConfig()
    exact_pairs = {
        tuple(sorted(f.record_ids)) for f in check_exact_duplicates(bills, cfg)
    }

    findings: list[Finding] = []
    ordered = sorted(bills, key=lambda x: x.bill_id)
    for i in range(len(ordered)):
        for j in range(i + 1, len(ordered)):
            ba, bb = ordered[i], ordered[j]
            if (ba.bill_id, bb.bill_id) in exact_pairs:
                continue
            if not _same_supplier(ba, bb):
                continue

            inv_a, inv_b = _norm_inv(ba.invoice_number), _norm_inv(bb.invoice_number)
            if not inv_a or not inv_b or inv_a == inv_b:
                continue

            sim = fuzz.ratio(inv_a, inv_b)
            if sim < cfg.near_dup_similarity_threshold:
                continue

            if ba.bill_date is None or bb.bill_date is None:
                continue
            date_diff = abs((ba.bill_date - bb.bill_date).days)
            if date_diff > cfg.near_dup_date_window_days:
                continue

            if ba.grand_total is None or bb.grand_total is None:
                continue
            total_diff = abs(ba.grand_total - bb.grand_total)
            allowed_total_diff = max(
                cfg.near_dup_total_tolerance,
                cfg.near_dup_total_rel_tolerance * max(ba.grand_total, bb.grand_total),
            )
            if total_diff > allowed_total_diff:
                continue

            findings.append(
                Finding(
                    error_type="near_duplicate",
                    record_ids=[ba.bill_id, bb.bill_id],
                    values_compared={
                        "invoice_number_a": ba.invoice_number,
                        "invoice_number_b": bb.invoice_number,
                        "similarity": round(sim, 2),
                        "date_diff_days": date_diff,
                        "grand_total_a": ba.grand_total,
                        "grand_total_b": bb.grand_total,
                        "total_diff": round(total_diff, 2),
                    },
                    evidence=(
                        f"Near duplicate: {ba.bill_id} ({ba.invoice_number}, {ba.bill_date}, {ba.grand_total}) "
                        f"vs {bb.bill_id} ({bb.invoice_number}, {bb.bill_date}, {bb.grand_total}) — "
                        f"similarity={sim:.1f}%, date_diff={date_diff}d, total_diff={total_diff:.2f}."
                    ),
                )
            )
    return findings


def _match_bills_and_ledger(
    bills: list[NormalizedBill],
    ledger_entries: list[LedgerEntry],
) -> tuple[
    list[tuple[NormalizedBill, LedgerEntry]],
    list[NormalizedBill],
    list[LedgerEntry],
]:
    """Match bills to ledger entries by bill_id, falling back to (supplier_id, invoice_number)."""
    ledger_by_bill_id: dict[str, LedgerEntry] = {}
    for led in ledger_entries:
        if led.bill_id:
            ledger_by_bill_id[led.bill_id] = led

    matched_pairs: list[tuple[NormalizedBill, LedgerEntry]] = []
    matched_ledger_ids: set[str] = set()
    unmatched_bills: list[NormalizedBill] = []

    # Pass 1: exact bill_id match
    for b in bills:
        led = ledger_by_bill_id.get(b.bill_id)
        if led is not None:
            matched_pairs.append((b, led))
            matched_ledger_ids.add(led.ledger_id)
        else:
            unmatched_bills.append(b)

    # Pass 2: fallback on (supplier_id, norm_invoice_number) for remaining ledger entries
    rem_ledger_by_key: dict[tuple[str, str], LedgerEntry] = {}
    for led in ledger_entries:
        if led.ledger_id not in matched_ledger_ids:
            rem_ledger_by_key[(led.supplier_id, _norm_inv(led.invoice_number))] = led

    still_unmatched_bills: list[NormalizedBill] = []
    for b in unmatched_bills:
        key = (b.supplier_id or "", _norm_inv(b.invoice_number))
        led = rem_ledger_by_key.get(key) if b.supplier_id and key[1] else None
        if led is not None and led.ledger_id not in matched_ledger_ids:
            matched_pairs.append((b, led))
            matched_ledger_ids.add(led.ledger_id)
        else:
            still_unmatched_bills.append(b)

    unmatched_ledgers = [
        led for led in ledger_entries if led.ledger_id not in matched_ledger_ids
    ]
    return matched_pairs, still_unmatched_bills, unmatched_ledgers


def check_bill_vs_ledger_mismatch(
    bills: list[NormalizedBill],
    ledger_entries: list[LedgerEntry],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Flag matched bill-ledger pairs whose grand_total vs ledger.amount differ beyond tolerance."""
    cfg = config or ValidatorConfig()
    matched_pairs, _, _ = _match_bills_and_ledger(bills, ledger_entries)
    findings: list[Finding] = []
    for bill, led in matched_pairs:
        if bill.grand_total is None:
            continue
        diff = abs(bill.grand_total - led.amount)
        if diff > cfg.amount_tolerance:
            findings.append(
                Finding(
                    error_type="bill_vs_ledger_mismatch",
                    record_ids=[bill.bill_id, led.ledger_id],
                    values_compared={
                        "bill_grand_total": bill.grand_total,
                        "ledger_amount": led.amount,
                        "diff": round(diff, 2),
                    },
                    evidence=(
                        f"{bill.bill_id} grand_total={bill.grand_total:.2f} != "
                        f"{led.ledger_id} amount={led.amount:.2f} (diff={diff:.2f} > tol={cfg.amount_tolerance})."
                    ),
                )
            )
    return findings


def _duplicate_secondary_bill_ids(
    bills: list[NormalizedBill],
    ledger_entries: list[LedgerEntry],
    config: ValidatorConfig,
) -> set[str]:
    """Identify secondary (duplicate) bill_ids from exact/near duplicate pairs.

    For each duplicate pair (a, b), if one has a ledger entry and the other does not,
    the one without a ledger entry is the duplicate copy; otherwise the higher bill_id is.
    """
    led_bill_ids = {led.bill_id for led in ledger_entries if led.bill_id}
    dup_findings = check_exact_duplicates(bills, config) + check_near_duplicates(bills, config)
    secondary: set[str] = set()
    for f in dup_findings:
        if len(f.record_ids) != 2:
            continue
        a, b = f.record_ids[0], f.record_ids[1]
        a_in_led, b_in_led = a in led_bill_ids, b in led_bill_ids
        if a_in_led and not b_in_led:
            secondary.add(b)
        elif b_in_led and not a_in_led:
            secondary.add(a)
        else:
            secondary.add(max(a, b))
    return secondary


def check_bill_with_no_ledger_entry(
    bills: list[NormalizedBill],
    ledger_entries: list[LedgerEntry],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Flag non-duplicate bills that have no corresponding entry in ledger_entries.csv."""
    cfg = config or ValidatorConfig()
    dup_secondary = _duplicate_secondary_bill_ids(bills, ledger_entries, cfg)
    _, unmatched_bills, _ = _match_bills_and_ledger(bills, ledger_entries)
    return [
        Finding(
            error_type="bill_with_no_ledger_entry",
            record_ids=[b.bill_id],
            values_compared={
                "bill_id": b.bill_id,
                "invoice_number": b.invoice_number,
                "supplier_id": b.supplier_id,
                "grand_total": b.grand_total,
            },
            evidence=(
                f"{b.bill_id} (invoice {b.invoice_number}, supplier {b.supplier_id}) "
                "has no matching entry in ledger_entries.csv."
            ),
        )
        for b in unmatched_bills
        if b.bill_id not in dup_secondary
    ]


def check_ledger_entry_with_no_bill(
    bills: list[NormalizedBill],
    ledger_entries: list[LedgerEntry],
) -> list[Finding]:
    """Flag ledger entries that have no corresponding bill."""
    _, _, unmatched_ledgers = _match_bills_and_ledger(bills, ledger_entries)
    return [
        Finding(
            error_type="ledger_entry_with_no_bill",
            record_ids=[led.ledger_id],
            values_compared={
                "ledger_id": led.ledger_id,
                "bill_id": led.bill_id,
                "invoice_number": led.invoice_number,
                "supplier_id": led.supplier_id,
                "amount": led.amount,
            },
            evidence=(
                f"{led.ledger_id} (bill_id={led.bill_id}, invoice {led.invoice_number}) "
                "has no matching bill."
            ),
        )
        for led in unmatched_ledgers
    ]


def check_payment_not_credited(
    ledger_entries: list[LedgerEntry],
    payments: list[Payment],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Flag payments in payments.csv not reflected as credited in ledger_entries.csv."""
    cfg = config or ValidatorConfig()
    ledger_by_bill: dict[str, LedgerEntry] = {
        led.bill_id: led for led in ledger_entries if led.bill_id
    }
    payments_by_bill: dict[str, list[Payment]] = defaultdict(list)
    for pay in payments:
        payments_by_bill[pay.bill_id].append(pay)

    findings: list[Finding] = []
    for bill_id, pays in sorted(payments_by_bill.items()):
        total_paid_csv = round(sum(p.amount for p in pays), 2)
        if total_paid_csv <= cfg.amount_tolerance:
            continue
        pay_ids = [p.payment_id for p in pays]
        led = ledger_by_bill.get(bill_id)

        if led is None:
            continue

        if led.status == "unpaid" or (led.paid_amount + cfg.amount_tolerance < total_paid_csv):
            findings.append(
                Finding(
                    error_type="payment_not_credited",
                    record_ids=pay_ids + [led.ledger_id, bill_id],
                    values_compared={
                        "bill_id": bill_id,
                        "ledger_id": led.ledger_id,
                        "payments_total": total_paid_csv,
                        "ledger_paid_amount": led.paid_amount,
                        "ledger_status": led.status,
                    },
                    evidence=(
                        f"Payments {pay_ids} total {total_paid_csv:.2f} for {bill_id}, "
                        f"but {led.ledger_id} shows paid_amount={led.paid_amount:.2f}, status={led.status!r}."
                    ),
                )
            )
    return findings


def _effective_due_date(
    bill: NormalizedBill,
    suppliers_by_id: dict[str, Supplier],
    ledger_entry: LedgerEntry | None,
) -> date | None:
    if bill.bill_date is not None and bill.supplier_id in suppliers_by_id:
        return bill.bill_date + timedelta(days=suppliers_by_id[bill.supplier_id].credit_days)
    if bill.due_date is not None:
        return bill.due_date
    if ledger_entry is not None:
        return ledger_entry.due_date
    return None


def check_overdue_unpaid_bills(
    bills: list[NormalizedBill],
    ledger_entries: list[LedgerEntry],
    payments: list[Payment],
    suppliers: list[Supplier],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Flag bills where due_date < as_of_date and the bill is not fully paid."""
    cfg = config or ValidatorConfig()
    suppliers_by_id = {s.supplier_id: s for s in suppliers}
    matched_pairs, unmatched_bills, _ = _match_bills_and_ledger(bills, ledger_entries)
    ledger_by_bill_id = {b.bill_id: led for b, led in matched_pairs}

    payments_by_bill: dict[str, float] = defaultdict(float)
    for p in payments:
        payments_by_bill[p.bill_id] += p.amount

    dup_secondary = _duplicate_secondary_bill_ids(bills, ledger_entries, cfg)

    findings: list[Finding] = []
    for bill in bills:
        if bill.bill_id in dup_secondary:
            continue
        led = ledger_by_bill_id.get(bill.bill_id)
        due_date = _effective_due_date(bill, suppliers_by_id, led)
        if due_date is None or due_date >= cfg.as_of_date:
            continue

        total_due = bill.grand_total if bill.grand_total is not None else (led.amount if led else 0.0)
        led_paid = led.paid_amount if led is not None else 0.0
        csv_paid = payments_by_bill.get(bill.bill_id, 0.0)
        effective_paid = max(led_paid, csv_paid)
        is_paid = (led is not None and led.status == "paid") or (
            effective_paid + cfg.amount_tolerance >= total_due
        )

        if not is_paid:
            rec_ids = [bill.bill_id] + ([led.ledger_id] if led else [])
            findings.append(
                Finding(
                    error_type="overdue_unpaid_bill",
                    record_ids=rec_ids,
                    values_compared={
                        "bill_date": str(bill.bill_date),
                        "due_date": str(due_date),
                        "as_of_date": str(cfg.as_of_date),
                        "grand_total": total_due,
                        "paid_amount": round(effective_paid, 2),
                        "ledger_status": led.status if led else None,
                    },
                    evidence=(
                        f"{bill.bill_id} due {due_date} < as_of_date {cfg.as_of_date} "
                        f"(paid={effective_paid:.2f} / total={total_due:.2f})."
                    ),
                )
            )
    return findings


def check_wrong_gst_amount(
    bills: list[NormalizedBill],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Flag bills where line-item taxable_value * gst_rate/100 differs from tax_total beyond tolerance."""
    cfg = config or ValidatorConfig()
    findings: list[Finding] = []

    for bill in bills:
        cgst = bill.cgst_total or 0.0
        sgst = bill.sgst_total or 0.0
        igst = bill.igst_total or 0.0
        component_sum = cgst + sgst + igst
        actual_tax = bill.tax_total if bill.tax_total is not None else component_sum

        valid_items = [
            it for it in bill.items if it.taxable_value is not None and it.gst_rate is not None
        ]
        if valid_items and len(valid_items) == len(bill.items):
            expected_tax = sum(
                (it.taxable_value or 0.0) * ((it.gst_rate or 0.0) / 100.0)
                for it in valid_items
            )
            diff = abs(actual_tax - expected_tax)
            if diff > cfg.gst_rounding_tolerance:
                findings.append(
                    Finding(
                        error_type="wrong_gst_amount",
                        record_ids=[bill.bill_id],
                        values_compared={
                            "expected_tax": round(expected_tax, 2),
                            "actual_tax_total": round(actual_tax, 2),
                            "diff": round(diff, 2),
                        },
                        evidence=(
                            f"{bill.bill_id} tax_total={actual_tax:.2f} vs "
                            f"sum(taxable*rate)={expected_tax:.2f} (diff={diff:.2f} > tol={cfg.gst_rounding_tolerance})."
                        ),
                    )
                )
                continue

        # Fallback check if line items lack gst_rate: compare tax_total vs cgst+sgst+igst
        if bill.tax_total is not None:
            comp_diff = abs(bill.tax_total - component_sum)
            if comp_diff > cfg.gst_rounding_tolerance:
                findings.append(
                    Finding(
                        error_type="wrong_gst_amount",
                        record_ids=[bill.bill_id],
                        values_compared={
                            "tax_total": bill.tax_total,
                            "cgst_sgst_igst_sum": round(component_sum, 2),
                            "diff": round(comp_diff, 2),
                        },
                        evidence=(
                            f"{bill.bill_id} tax_total={bill.tax_total:.2f} != "
                            f"cgst+sgst+igst={component_sum:.2f} (diff={comp_diff:.2f})."
                        ),
                    )
                )
    return findings


def check_tax_type_mixup(
    bills: list[NormalizedBill],
    suppliers: list[Supplier],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Flag intra-state bills using IGST or inter-state bills using CGST/SGST."""
    cfg = config or ValidatorConfig()
    suppliers_by_id = {s.supplier_id: s for s in suppliers}
    findings: list[Finding] = []

    for bill in bills:
        gstin = _norm_gstin(bill.supplier_gstin)
        sup_state: str | None = None
        if len(gstin) >= 2 and gstin[:2].isdigit():
            sup_state = gstin[:2]
        elif bill.supplier_state_code:
            sup_state = bill.supplier_state_code
        elif bill.supplier_id and bill.supplier_id in suppliers_by_id:
            sup_state = suppliers_by_id[bill.supplier_id].state_code

        if not sup_state:
            continue

        cgst = bill.cgst_total or 0.0
        sgst = bill.sgst_total or 0.0
        igst = bill.igst_total or 0.0
        total_tax = bill.tax_total if bill.tax_total is not None else (cgst + sgst + igst)
        if total_tax <= cfg.amount_tolerance:
            continue

        is_same_state = sup_state == cfg.shop_state_code
        tol = cfg.amount_tolerance

        if is_same_state:
            bad = (igst > tol) or (cgst <= tol and sgst <= tol)
            expected_type = "CGST+SGST"
        else:
            bad = (cgst > tol) or (sgst > tol) or (igst <= tol)
            expected_type = "IGST"

        if bad:
            findings.append(
                Finding(
                    error_type="tax_type_mixup",
                    record_ids=[bill.bill_id],
                    values_compared={
                        "supplier_state_code": sup_state,
                        "shop_state_code": cfg.shop_state_code,
                        "expected_tax_type": expected_type,
                        "cgst_total": cgst,
                        "sgst_total": sgst,
                        "igst_total": igst,
                    },
                    evidence=(
                        f"{bill.bill_id} supplier_state={sup_state} vs shop_state={cfg.shop_state_code} "
                        f"requires {expected_type}, got CGST={cgst:.2f}, SGST={sgst:.2f}, IGST={igst:.2f}."
                    ),
                )
            )
    return findings


def check_invalid_gstin(bills: list[NormalizedBill]) -> list[Finding]:
    """Flag bills with missing, malformed, or checksum-invalid supplier_gstin."""
    findings: list[Finding] = []
    for bill in bills:
        ok, reason = is_valid_gstin(bill.supplier_gstin)
        if not ok:
            findings.append(
                Finding(
                    error_type="invalid_gstin",
                    record_ids=[bill.bill_id],
                    values_compared={
                        "supplier_gstin": bill.supplier_gstin,
                        "reason": reason,
                    },
                    evidence=f"{bill.bill_id} has invalid supplier_gstin {bill.supplier_gstin!r}: {reason}.",
                )
            )
    return findings


def _match_bills_and_gstr2b(
    bills: list[NormalizedBill],
    gstr2b_entries: list[GSTR2BEntry],
) -> tuple[
    list[tuple[NormalizedBill, GSTR2BEntry]],
    list[NormalizedBill],
    list[GSTR2BEntry],
]:
    """Match bills to GSTR-2B by (gstin, invoice_number), falling back to (supplier_name, invoice_number)."""
    matched_pairs: list[tuple[NormalizedBill, GSTR2BEntry]] = []
    matched_g2b_ids: set[str] = set()
    unmatched_bills: list[NormalizedBill] = []

    g2b_by_gstin_inv: dict[tuple[str, str], GSTR2BEntry] = {}
    for g in gstr2b_entries:
        g2b_by_gstin_inv[(_norm_gstin(g.supplier_gstin), _norm_inv(g.invoice_number))] = g

    # Pass 1: exact (supplier_gstin, invoice_number) — allow multiple bills (e.g. original + duplicate) to match
    for b in bills:
        key = (_norm_gstin(b.supplier_gstin), _norm_inv(b.invoice_number))
        g = g2b_by_gstin_inv.get(key)
        if g is not None:
            matched_pairs.append((b, g))
            matched_g2b_ids.add(g.gstr2b_id)
        else:
            unmatched_bills.append(b)

    # Pass 2: fallback on (supplier_name, invoice_number) for remaining bills (handles corrupted/OCR GSTIN)
    g2b_by_inv: dict[str, list[GSTR2BEntry]] = defaultdict(list)
    for g in gstr2b_entries:
        g2b_by_inv[_norm_inv(g.invoice_number)].append(g)

    still_unmatched_bills: list[NormalizedBill] = []
    for b in unmatched_bills:
        inv = _norm_inv(b.invoice_number)
        b_name = _norm_str(b.supplier_name)
        matched_g: GSTR2BEntry | None = None
        for g in g2b_by_inv.get(inv, []):
            if b_name and fuzz.ratio(b_name, _norm_str(g.supplier_name)) >= 85.0:
                matched_g = g
                break
        if matched_g is not None:
            matched_pairs.append((b, matched_g))
            matched_g2b_ids.add(matched_g.gstr2b_id)
        else:
            still_unmatched_bills.append(b)

    unmatched_g2b = [g for g in gstr2b_entries if g.gstr2b_id not in matched_g2b_ids]
    return matched_pairs, still_unmatched_bills, unmatched_g2b


def check_bill_missing_from_gstr2b(
    bills: list[NormalizedBill],
    gstr2b_entries: list[GSTR2BEntry],
    ledger_entries: list[LedgerEntry] | None = None,
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Flag non-duplicate bills not present in simulated_gstr2b.json."""
    cfg = config or ValidatorConfig()
    dup_secondary = _duplicate_secondary_bill_ids(bills, ledger_entries or [], cfg)
    _, unmatched_bills, _ = _match_bills_and_gstr2b(bills, gstr2b_entries)
    return [
        Finding(
            error_type="bill_missing_from_gstr2b",
            record_ids=[b.bill_id],
            values_compared={
                "bill_id": b.bill_id,
                "supplier_gstin": b.supplier_gstin,
                "invoice_number": b.invoice_number,
            },
            evidence=(
                f"{b.bill_id} (GSTIN={b.supplier_gstin}, invoice={b.invoice_number}) "
                "is missing from GSTR-2B."
            ),
        )
        for b in unmatched_bills
        if b.bill_id not in dup_secondary
    ]


def check_gstr2b_entry_with_no_bill(
    bills: list[NormalizedBill],
    gstr2b_entries: list[GSTR2BEntry],
) -> list[Finding]:
    """Flag GSTR-2B entries with no corresponding bill."""
    _, _, unmatched_g2b = _match_bills_and_gstr2b(bills, gstr2b_entries)
    return [
        Finding(
            error_type="gstr2b_entry_with_no_bill",
            record_ids=[g.gstr2b_id],
            values_compared={
                "gstr2b_id": g.gstr2b_id,
                "supplier_gstin": g.supplier_gstin,
                "invoice_number": g.invoice_number,
                "invoice_value": g.invoice_value,
            },
            evidence=(
                f"{g.gstr2b_id} (GSTIN={g.supplier_gstin}, invoice={g.invoice_number}, "
                f"value={g.invoice_value:.2f}) has no matching bill."
            ),
        )
        for g in unmatched_g2b
    ]


def check_amount_mismatch_against_gstr2b(
    bills: list[NormalizedBill],
    gstr2b_entries: list[GSTR2BEntry],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Flag matched (bill, GSTR-2B) pairs whose invoice_value or taxable_value differs beyond tolerance."""
    cfg = config or ValidatorConfig()
    matched_pairs, _, _ = _match_bills_and_gstr2b(bills, gstr2b_entries)
    findings: list[Finding] = []

    for bill, g2b in matched_pairs:
        grand_diff = (
            abs(bill.grand_total - g2b.invoice_value)
            if bill.grand_total is not None
            else 0.0
        )
        sub_diff = (
            abs(bill.subtotal - g2b.taxable_value)
            if bill.subtotal is not None
            else 0.0
        )
        if grand_diff > cfg.amount_tolerance or sub_diff > cfg.amount_tolerance:
            findings.append(
                Finding(
                    error_type="amount_mismatch_against_gstr2b",
                    record_ids=[bill.bill_id, g2b.gstr2b_id],
                    values_compared={
                        "bill_grand_total": bill.grand_total,
                        "gstr2b_invoice_value": g2b.invoice_value,
                        "bill_subtotal": bill.subtotal,
                        "gstr2b_taxable_value": g2b.taxable_value,
                        "grand_diff": round(grand_diff, 2),
                        "subtotal_diff": round(sub_diff, 2),
                    },
                    evidence=(
                        f"{bill.bill_id} (total={bill.grand_total}, subtotal={bill.subtotal}) vs "
                        f"{g2b.gstr2b_id} (invoice_value={g2b.invoice_value}, taxable={g2b.taxable_value}) — "
                        f"grand_diff={grand_diff:.2f}, subtotal_diff={sub_diff:.2f}."
                    ),
                )
            )
    return findings


def run_all_validators(
    bills: list[NormalizedBill],
    ledger_entries: list[LedgerEntry],
    payments: list[Payment],
    gstr2b_entries: list[GSTR2BEntry],
    suppliers: list[Supplier],
    config: ValidatorConfig | None = None,
) -> list[Finding]:
    """Run all 13 deterministic validators and return the combined list of Finding objects."""
    cfg = config or ValidatorConfig()
    findings: list[Finding] = []
    findings.extend(check_exact_duplicates(bills, cfg))
    findings.extend(check_near_duplicates(bills, cfg))
    findings.extend(check_bill_vs_ledger_mismatch(bills, ledger_entries, cfg))
    findings.extend(check_bill_with_no_ledger_entry(bills, ledger_entries, cfg))
    findings.extend(check_ledger_entry_with_no_bill(bills, ledger_entries))
    findings.extend(check_payment_not_credited(ledger_entries, payments, cfg))
    findings.extend(check_overdue_unpaid_bills(bills, ledger_entries, payments, suppliers, cfg))
    findings.extend(check_wrong_gst_amount(bills, cfg))
    findings.extend(check_tax_type_mixup(bills, suppliers, cfg))
    findings.extend(check_invalid_gstin(bills))
    findings.extend(check_bill_missing_from_gstr2b(bills, gstr2b_entries, ledger_entries, cfg))
    findings.extend(check_gstr2b_entry_with_no_bill(bills, gstr2b_entries))
    findings.extend(check_amount_mismatch_against_gstr2b(bills, gstr2b_entries, cfg))
    return findings
