"""CSV import (templates, preview, confirm) for ledger, payments, and GSTR-2B + official JSON placeholder."""

import csv
from datetime import date
import io
from typing import Any, Literal
import uuid

from api.db.models import GSTR2BEntryRow, LedgerEntryRow, PaymentRow
from api.db.tenant import TenantRepository
from api.errors import APIError
from validators.checks import is_valid_gstin

ImportKind = Literal["ledger", "payments", "gstr2b"]

CSV_TEMPLATES: dict[ImportKind, tuple[list[str], list[str]]] = {
    "ledger": (
        [
            "supplier_id",
            "invoice_number",
            "entry_date",
            "due_date",
            "amount",
            "paid_amount",
            "status",
            "bill_id",
        ],
        [
            "SUP-001",
            "INV-2026-0001",
            "2026-08-01",
            "2026-08-16",
            "11800.00",
            "0.00",
            "unpaid",
            "",
        ],
    ),
    "payments": (
        [
            "supplier_id",
            "bill_id",
            "payment_date",
            "amount",
            "mode",
            "reference",
        ],
        [
            "SUP-001",
            "",
            "2026-08-10",
            "5000.00",
            "UPI",
            "UPI-REF-123456",
        ],
    ),
    "gstr2b": (
        [
            "supplier_gstin",
            "supplier_name",
            "invoice_number",
            "invoice_date",
            "taxable_value",
            "cgst",
            "sgst",
            "igst",
            "invoice_value",
        ],
        [
            "33AABCS1429B1Z1",
            "Sample Supplier Pvt Ltd",
            "INV-2026-0001",
            "2026-08-01",
            "10000.00",
            "900.00",
            "900.00",
            "0.00",
            "11800.00",
        ],
    ),
}

VALID_LEDGER_STATUSES = {"paid", "unpaid", "partial"}
VALID_PAYMENT_MODES = {"UPI", "NEFT", "RTGS", "CHEQUE"}


def render_csv_template(kind: ImportKind) -> str:
    """Return a downloadable CSV template with header + one example row."""
    headers, sample = CSV_TEMPLATES[kind]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerow(sample)
    return buf.getvalue()


def _parse_iso_date(raw: str, field: str) -> date:
    val = (raw or "").strip()
    if not val:
        raise ValueError(f"{field} is required (YYYY-MM-DD)")
    try:
        return date.fromisoformat(val[:10])
    except ValueError as exc:
        raise ValueError(f"{field} must be YYYY-MM-DD (got {val!r})") from exc


def _parse_float(raw: str, field: str, default: float | None = None) -> float:
    val = (raw or "").strip()
    if not val:
        if default is not None:
            return default
        raise ValueError(f"{field} is required")
    try:
        num = float(val.replace(",", ""))
    except ValueError as exc:
        raise ValueError(f"{field} must be a number (got {val!r})") from exc
    if num < 0:
        raise ValueError(f"{field} cannot be negative")
    return round(num, 2)


def preview_csv_import(
    repo: TenantRepository,
    kind: ImportKind,
    csv_bytes: bytes,
) -> dict[str, Any]:
    """Validate CSV rows and identify duplicates WITHOUT saving anything to the database."""
    if not csv_bytes:
        raise APIError(400, "empty_file", "Uploaded CSV file is empty.")
    try:
        text = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise APIError(400, "invalid_encoding", "CSV file must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise APIError(400, "empty_csv", "CSV file has no header row.")

    suppliers = repo.session.scalars(repo.select_suppliers()).all()
    sup_ids = {s.supplier_id for s in suppliers}
    sup_by_gstin = {s.gstin.upper(): s for s in suppliers}

    existing_keys: set[tuple[Any, ...]] = set()
    if kind == "ledger":
        for row in repo.session.scalars(repo.select_ledger_entries()).all():
            existing_keys.add(
                (row.supplier_id, row.invoice_number.strip().upper(), row.entry_date.isoformat())
            )
    elif kind == "payments":
        for row in repo.session.scalars(repo.select_payments()).all():
            existing_keys.add(
                (
                    row.supplier_id,
                    row.payment_date.isoformat(),
                    round(row.amount, 2),
                    row.reference.strip().upper(),
                )
            )
    elif kind == "gstr2b":
        for row in repo.session.scalars(repo.select_gstr2b_entries()).all():
            existing_keys.add(
                (row.supplier_gstin.strip().upper(), row.invoice_number.strip().upper())
            )

    seen_in_file: set[tuple[Any, ...]] = set()
    valid_rows: list[dict[str, Any]] = []
    duplicate_rows: list[dict[str, Any]] = []
    error_rows: list[dict[str, Any]] = []

    for row_num, raw in enumerate(reader, start=2):
        cleaned = {
            (k.strip().lower() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in raw.items()
        }
        if not any(cleaned.values()):
            continue

        try:
            if kind == "ledger":
                sup_id = cleaned.get("supplier_id", "")
                if sup_id not in sup_ids:
                    raise ValueError(f"Unknown supplier_id '{sup_id}' for this shop")
                inv = cleaned.get("invoice_number", "")
                if not inv:
                    raise ValueError("invoice_number is required")
                entry_dt = _parse_iso_date(cleaned.get("entry_date", ""), "entry_date")
                due_dt = _parse_iso_date(cleaned.get("due_date", ""), "due_date")
                amount = _parse_float(cleaned.get("amount", ""), "amount")
                paid = _parse_float(cleaned.get("paid_amount", ""), "paid_amount", default=0.0)
                status = cleaned.get("status", "unpaid").lower() or "unpaid"
                if status not in VALID_LEDGER_STATUSES:
                    raise ValueError(f"status must be one of {sorted(VALID_LEDGER_STATUSES)}")
                bill_id = cleaned.get("bill_id") or None
                dedup_key = (sup_id, inv.upper(), entry_dt.isoformat())
                parsed = {
                    "row_number": row_num,
                    "supplier_id": sup_id,
                    "invoice_number": inv,
                    "entry_date": entry_dt.isoformat(),
                    "due_date": due_dt.isoformat(),
                    "amount": amount,
                    "paid_amount": paid,
                    "status": status,
                    "bill_id": bill_id,
                }
            elif kind == "payments":
                sup_id = cleaned.get("supplier_id", "")
                if sup_id not in sup_ids:
                    raise ValueError(f"Unknown supplier_id '{sup_id}' for this shop")
                pay_dt = _parse_iso_date(cleaned.get("payment_date", ""), "payment_date")
                amount = _parse_float(cleaned.get("amount", ""), "amount")
                if amount <= 0:
                    raise ValueError("amount must be greater than 0")
                mode = cleaned.get("mode", "UPI").upper()
                if mode not in VALID_PAYMENT_MODES:
                    raise ValueError(f"mode must be one of {sorted(VALID_PAYMENT_MODES)}")
                ref = cleaned.get("reference", "")
                bill_id = cleaned.get("bill_id", "")
                dedup_key = (sup_id, pay_dt.isoformat(), amount, ref.upper())
                parsed = {
                    "row_number": row_num,
                    "supplier_id": sup_id,
                    "bill_id": bill_id,
                    "payment_date": pay_dt.isoformat(),
                    "amount": amount,
                    "mode": mode,
                    "reference": ref,
                }
            else:
                gstin = cleaned.get("supplier_gstin", "").upper()
                ok_gstin, reason = is_valid_gstin(gstin)
                if not ok_gstin:
                    raise ValueError(f"Invalid supplier_gstin: {reason}")
                inv = cleaned.get("invoice_number", "")
                if not inv:
                    raise ValueError("invoice_number is required")
                inv_dt = _parse_iso_date(cleaned.get("invoice_date", ""), "invoice_date")
                taxable = _parse_float(cleaned.get("taxable_value", ""), "taxable_value")
                cgst = _parse_float(cleaned.get("cgst", ""), "cgst", default=0.0)
                sgst = _parse_float(cleaned.get("sgst", ""), "sgst", default=0.0)
                igst = _parse_float(cleaned.get("igst", ""), "igst", default=0.0)
                inv_val = _parse_float(cleaned.get("invoice_value", ""), "invoice_value")
                sup_name = cleaned.get("supplier_name") or (
                    sup_by_gstin[gstin].name if gstin in sup_by_gstin else gstin
                )
                dedup_key = (gstin, inv.upper())
                parsed = {
                    "row_number": row_num,
                    "supplier_gstin": gstin,
                    "supplier_name": sup_name,
                    "invoice_number": inv,
                    "invoice_date": inv_dt.isoformat(),
                    "taxable_value": taxable,
                    "cgst": cgst,
                    "sgst": sgst,
                    "igst": igst,
                    "invoice_value": inv_val,
                }

            if dedup_key in existing_keys or dedup_key in seen_in_file:
                duplicate_rows.append(
                    {
                        "row_number": row_num,
                        "reason": "Duplicate row (already exists or repeated in CSV)",
                        "data": parsed,
                    }
                )
            else:
                seen_in_file.add(dedup_key)
                valid_rows.append(parsed)
        except ValueError as exc:
            error_rows.append({"row_number": row_num, "error": str(exc), "raw": cleaned})

    return {
        "kind": kind,
        "total_rows": len(valid_rows) + len(duplicate_rows) + len(error_rows),
        "valid_count": len(valid_rows),
        "duplicate_count": len(duplicate_rows),
        "error_count": len(error_rows),
        "valid_rows": valid_rows,
        "duplicate_rows": duplicate_rows,
        "error_rows": error_rows,
    }


def confirm_csv_import(
    repo: TenantRepository,
    user_id: int,
    kind: ImportKind,
    csv_bytes: bytes,
) -> dict[str, Any]:
    """Re-validate and persist all valid non-duplicate rows from the CSV into repo.shop_id."""
    preview = preview_csv_import(repo, kind, csv_bytes)
    inserted = 0

    for row in preview["valid_rows"]:
        if kind == "ledger":
            repo.session.add(
                LedgerEntryRow(
                    ledger_id=f"LED-{uuid.uuid4().hex[:10].upper()}",
                    shop_id=repo.shop_id,
                    bill_id=row["bill_id"],
                    invoice_number=row["invoice_number"],
                    supplier_id=row["supplier_id"],
                    entry_date=date.fromisoformat(row["entry_date"]),
                    due_date=date.fromisoformat(row["due_date"]),
                    amount=row["amount"],
                    paid_amount=row["paid_amount"],
                    status=row["status"],
                )
            )
            inserted += 1
        elif kind == "payments":
            repo.session.add(
                PaymentRow(
                    payment_id=f"PAY-{uuid.uuid4().hex[:10].upper()}",
                    shop_id=repo.shop_id,
                    bill_id=row["bill_id"],
                    supplier_id=row["supplier_id"],
                    payment_date=date.fromisoformat(row["payment_date"]),
                    amount=row["amount"],
                    mode=row["mode"],
                    reference=row["reference"],
                )
            )
            inserted += 1
        else:
            repo.session.add(
                GSTR2BEntryRow(
                    gstr2b_id=f"G2B-{uuid.uuid4().hex[:10].upper()}",
                    shop_id=repo.shop_id,
                    supplier_gstin=row["supplier_gstin"],
                    supplier_name=row["supplier_name"],
                    invoice_number=row["invoice_number"],
                    invoice_date=date.fromisoformat(row["invoice_date"]),
                    taxable_value=row["taxable_value"],
                    cgst=row["cgst"],
                    sgst=row["sgst"],
                    igst=row["igst"],
                    invoice_value=row["invoice_value"],
                )
            )
            inserted += 1

    repo.audit(
        user_id,
        f"csv_import_{kind}",
        {
            "inserted": inserted,
            "skipped_duplicates": preview["duplicate_count"],
            "errors": preview["error_count"],
        },
    )
    repo.session.commit()
    return {
        "kind": kind,
        "inserted": inserted,
        "skipped_duplicates": preview["duplicate_count"],
        "error_count": preview["error_count"],
        "error_rows": preview["error_rows"],
    }


def parse_official_gstr2b_json(_payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Placeholder for official GST portal Form GSTR-2B JSON parser.

    Intentionally not guessed without a real anonymized sample.
    Sample needed: an anonymized Form GSTR-2B JSON file downloaded from the GST Portal
    (Services -> Returns -> Returns Dashboard -> Form GSTR-2B -> Download JSON).
    """
    raise NotImplementedError(
        "Official GSTR-2B JSON parser is not implemented yet. "
        "Provide an anonymized GST Portal Form GSTR-2B JSON export sample, or use the CSV template."
    )
