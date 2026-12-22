"""Input loaders for Stage 3 validators (never reads ground_truth.json)."""

import csv
import json
from datetime import date
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

from data_gen.models import GSTR2BEntry, LedgerEntry, Payment, Supplier
from validators.models import NormalizedBill, NormalizedLineItem


def _unwrap(field: Any) -> Any:
    """Unwrap {"value": ..., "confidence": ...} dicts or return raw values."""
    if isinstance(field, dict) and "value" in field:
        return field["value"]
    return field


def _to_float(val: Any) -> float | None:
    val = _unwrap(val)
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _to_str(val: Any) -> str:
    val = _unwrap(val)
    return "" if val is None else str(val).strip()


def _to_date(val: Any) -> date | None:
    val = _unwrap(val)
    if val is None or val == "":
        return None
    if isinstance(val, date):
        return val
    try:
        return date.fromisoformat(str(val).strip()[:10])
    except ValueError:
        return None


def _norm_text(s: str) -> str:
    return " ".join(s.strip().upper().split())


def _resolve_supplier_id(
    raw_supplier_id: str | None,
    supplier_gstin: str,
    supplier_name: str,
    suppliers: list[Supplier],
) -> str | None:
    """Resolve supplier_id from explicit id, GSTIN, or supplier name."""
    if raw_supplier_id:
        return raw_supplier_id

    gstin_norm = _norm_text(supplier_gstin).replace(" ", "")
    if gstin_norm:
        for sup in suppliers:
            if _norm_text(sup.gstin) == gstin_norm:
                return sup.supplier_id

    name_norm = _norm_text(supplier_name)
    if name_norm:
        for sup in suppliers:
            if _norm_text(sup.name) == name_norm:
                return sup.supplier_id
        best_id: str | None = None
        best_score = 0.0
        for sup in suppliers:
            score = fuzz.ratio(name_norm, _norm_text(sup.name))
            if score > best_score:
                best_score = score
                best_id = sup.supplier_id
        if best_score >= 85.0:
            return best_id

    return None


def normalize_bill_record(
    raw: dict[str, Any],
    suppliers: list[Supplier] | None = None,
) -> NormalizedBill:
    """Convert either an extracted bill record or a metadata bill dict into NormalizedBill."""
    suppliers = suppliers or []
    src = raw.get("extracted") if isinstance(raw.get("extracted"), dict) else raw

    supplier_gstin = _to_str(src.get("supplier_gstin"))
    supplier_name = _to_str(src.get("supplier_name"))
    raw_sup_id = _to_str(raw.get("supplier_id") or src.get("supplier_id")) or None
    supplier_id = _resolve_supplier_id(raw_sup_id, supplier_gstin, supplier_name, suppliers)

    raw_state = _to_str(raw.get("supplier_state_code") or src.get("supplier_state_code")) or None
    if not raw_state and len(supplier_gstin) >= 2 and supplier_gstin[:2].isdigit():
        raw_state = supplier_gstin[:2]

    items: list[NormalizedLineItem] = []
    for item in src.get("items") or []:
        items.append(
            NormalizedLineItem(
                description=_to_str(item.get("description")),
                hsn_code=_to_str(item.get("hsn_code")) or None,
                quantity=_to_float(item.get("quantity")),
                unit_price=_to_float(item.get("unit_price")),
                taxable_value=_to_float(item.get("taxable_value")),
                gst_rate=_to_float(item.get("gst_rate")),
                cgst=_to_float(item.get("cgst")),
                sgst=_to_float(item.get("sgst")),
                igst=_to_float(item.get("igst")),
                line_total=_to_float(item.get("line_total")),
            )
        )

    return NormalizedBill(
        bill_id=str(raw.get("bill_id") or ""),
        pdf_filename=raw.get("pdf_filename"),
        invoice_number=_to_str(src.get("invoice_number")),
        bill_date=_to_date(src.get("bill_date")),
        due_date=_to_date(src.get("due_date")),
        supplier_id=supplier_id,
        supplier_name=supplier_name,
        supplier_gstin=supplier_gstin,
        supplier_state_code=raw_state,
        items=items,
        subtotal=_to_float(src.get("subtotal")),
        cgst_total=_to_float(src.get("cgst_total")),
        sgst_total=_to_float(src.get("sgst_total")),
        igst_total=_to_float(src.get("igst_total")),
        tax_total=_to_float(src.get("tax_total")),
        grand_total=_to_float(src.get("grand_total")),
    )


def load_suppliers(path: Path) -> list[Supplier]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Supplier.model_validate(row) for row in data]


def load_bills(path: Path, suppliers: list[Supplier] | None = None) -> list[NormalizedBill]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [normalize_bill_record(row, suppliers=suppliers) for row in data]


def load_ledger(path: Path) -> list[LedgerEntry]:
    entries: list[LedgerEntry] = []
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            entries.append(
                LedgerEntry(
                    ledger_id=row["ledger_id"].strip(),
                    bill_id=row["bill_id"].strip() or None,
                    invoice_number=row["invoice_number"].strip(),
                    supplier_id=row["supplier_id"].strip(),
                    entry_date=date.fromisoformat(row["entry_date"].strip()),
                    due_date=date.fromisoformat(row["due_date"].strip()),
                    amount=float(row["amount"]),
                    paid_amount=float(row["paid_amount"]),
                    status=row["status"].strip(),  # type: ignore[arg-type]
                )
            )
    return entries


def load_payments(path: Path) -> list[Payment]:
    payments: list[Payment] = []
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            payments.append(
                Payment(
                    payment_id=row["payment_id"].strip(),
                    bill_id=row["bill_id"].strip(),
                    supplier_id=row["supplier_id"].strip(),
                    payment_date=date.fromisoformat(row["payment_date"].strip()),
                    amount=float(row["amount"]),
                    mode=row["mode"].strip(),  # type: ignore[arg-type]
                    reference=row["reference"].strip(),
                )
            )
    return payments


def load_gstr2b(path: Path) -> list[GSTR2BEntry]:
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data["entries"] if isinstance(data, dict) else data
    return [GSTR2BEntry.model_validate(row) for row in entries]


def load_inputs(
    bills_path: Path,
    data_dir: Path,
) -> dict[str, Any]:
    """Load all reconciliation inputs (never reads ground_truth.json)."""
    suppliers = load_suppliers(data_dir / "suppliers.json")
    bills = load_bills(bills_path, suppliers=suppliers)
    ledger_entries = load_ledger(data_dir / "ledger_entries.csv")
    payments = load_payments(data_dir / "payments.csv")
    gstr2b_entries = load_gstr2b(data_dir / "simulated_gstr2b.json")
    return {
        "suppliers": suppliers,
        "bills": bills,
        "ledger_entries": ledger_entries,
        "payments": payments,
        "gstr2b_entries": gstr2b_entries,
    }
