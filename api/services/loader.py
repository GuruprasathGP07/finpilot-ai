"""Idempotent loader for demo data and extracted bills (never reads ground_truth.json)."""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import delete
from sqlalchemy.orm import Session

from api.auth.security import ensure_default_shop
from api.db.models import (
    BillRow,
    GSTR2BEntryRow,
    LedgerEntryRow,
    LineItemRow,
    PaymentRow,
    SupplierRow,
)
from validators.loader import (
    load_gstr2b,
    load_ledger,
    load_payments,
    load_suppliers,
    normalize_bill_record,
)

BILL_CONF_FIELDS = (
    "invoice_number",
    "bill_date",
    "due_date",
    "supplier_name",
    "supplier_gstin",
    "buyer_gstin",
    "subtotal",
    "cgst_total",
    "sgst_total",
    "igst_total",
    "tax_total",
    "grand_total",
)

ITEM_CONF_FIELDS = (
    "description",
    "hsn_code",
    "quantity",
    "unit_price",
    "taxable_value",
    "gst_rate",
    "cgst",
    "sgst",
    "igst",
    "line_total",
)


def extract_field_confidences(extracted: dict[str, Any]) -> dict[str, float]:
    """Pull per-field confidence scores from an extracted bill payload."""
    confs: dict[str, float] = {}
    for field_name in BILL_CONF_FIELDS:
        obj = extracted.get(field_name)
        if isinstance(obj, dict) and obj.get("confidence") is not None:
            confs[field_name] = float(obj["confidence"])
    return confs


def extract_item_confidences(item: dict[str, Any]) -> dict[str, float]:
    """Pull per-field confidence scores from an extracted line-item payload."""
    confs: dict[str, float] = {}
    for field_name in ITEM_CONF_FIELDS:
        obj = item.get(field_name)
        if isinstance(obj, dict) and obj.get("confidence") is not None:
            confs[field_name] = float(obj["confidence"])
    return confs


def is_possibly_misread(supplier_gstin: str | None, confidences: dict[str, Any]) -> bool:
    """Return True when supplier GSTIN length != 15 or GSTIN confidence < 0.9."""
    if len((supplier_gstin or "").strip()) != 15:
        return True
    gstin_conf = confidences.get("supplier_gstin")
    if gstin_conf is not None and float(gstin_conf) < 0.9:
        return True
    return False


def _extract_buyer_gstin(extracted: dict[str, Any]) -> str | None:
    obj = extracted.get("buyer_gstin")
    if isinstance(obj, dict):
        val = obj.get("value")
        return str(val).strip() if val is not None else None
    return str(obj).strip() if obj is not None else None


def load_demo_data(
    session: Session,
    data_dir: Path,
    extracted_bills_path: Path,
    shop_id: int | None = None,
) -> dict[str, int]:
    """Load suppliers, bills, ledger, payments, and simulated GSTR-2B idempotently into shop_id.

    Never reads ground_truth.json. Safe to run multiple times without creating duplicates.
    """
    resolved_shop_id = shop_id if shop_id is not None else ensure_default_shop(session).id
    suppliers = load_suppliers(data_dir / "suppliers.json")
    for sup in suppliers:
        session.merge(
            SupplierRow(
                supplier_id=sup.supplier_id,
                shop_id=resolved_shop_id,
                name=sup.name,
                gstin=sup.gstin,
                state_code=sup.state_code,
                state_name=sup.state_name,
                credit_days=sup.credit_days,
                address=sup.address,
                layout_id=sup.layout_id,
                is_active=True,
            )
        )
    session.flush()

    raw_bills = json.loads(extracted_bills_path.read_text(encoding="utf-8"))
    total_items = 0
    for raw in raw_bills:
        norm = normalize_bill_record(raw, suppliers=suppliers)
        ext = raw.get("extracted") if isinstance(raw.get("extracted"), dict) else {}
        confs = extract_field_confidences(ext)
        bill_row = BillRow(
            bill_id=norm.bill_id,
            shop_id=resolved_shop_id,
            source_file=raw.get("pdf_filename"),
            file_hash=raw.get("file_hash"),
            invoice_number=norm.invoice_number,
            bill_date=norm.bill_date,
            due_date=norm.due_date,
            supplier_id=norm.supplier_id,
            supplier_name=norm.supplier_name,
            supplier_gstin=norm.supplier_gstin,
            supplier_state_code=norm.supplier_state_code,
            buyer_gstin=_extract_buyer_gstin(ext),
            subtotal=norm.subtotal,
            cgst_total=norm.cgst_total,
            sgst_total=norm.sgst_total,
            igst_total=norm.igst_total,
            tax_total=norm.tax_total,
            grand_total=norm.grand_total,
            confidences=confs,
            possibly_misread=is_possibly_misread(norm.supplier_gstin, confs),
            extraction_mode=raw.get("mode"),
            model_name=raw.get("model_name"),
            edit_history=[],
        )
        session.merge(bill_row)
        session.flush()

        session.execute(
            delete(LineItemRow).where(
                LineItemRow.bill_id == norm.bill_id,
                LineItemRow.shop_id == resolved_shop_id,
            )
        )
        raw_items = ext.get("items") or []
        for idx, item in enumerate(norm.items):
            raw_item = raw_items[idx] if idx < len(raw_items) and isinstance(raw_items[idx], dict) else {}
            session.add(
                LineItemRow(
                    shop_id=resolved_shop_id,
                    bill_id=norm.bill_id,
                    item_index=idx,
                    description=item.description,
                    hsn_code=item.hsn_code,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    taxable_value=item.taxable_value,
                    gst_rate=item.gst_rate,
                    cgst=item.cgst,
                    sgst=item.sgst,
                    igst=item.igst,
                    line_total=item.line_total,
                    confidences=extract_item_confidences(raw_item),
                )
            )
            total_items += 1

    ledger_entries = load_ledger(data_dir / "ledger_entries.csv")
    for led in ledger_entries:
        session.merge(
            LedgerEntryRow(
                ledger_id=led.ledger_id,
                shop_id=resolved_shop_id,
                bill_id=led.bill_id,
                invoice_number=led.invoice_number,
                supplier_id=led.supplier_id,
                entry_date=led.entry_date,
                due_date=led.due_date,
                amount=led.amount,
                paid_amount=led.paid_amount,
                status=led.status,
            )
        )

    payments = load_payments(data_dir / "payments.csv")
    for pay in payments:
        session.merge(
            PaymentRow(
                payment_id=pay.payment_id,
                shop_id=resolved_shop_id,
                bill_id=pay.bill_id,
                supplier_id=pay.supplier_id,
                payment_date=pay.payment_date,
                amount=pay.amount,
                mode=pay.mode,
                reference=pay.reference,
            )
        )

    gstr2b_entries = load_gstr2b(data_dir / "simulated_gstr2b.json")
    for entry in gstr2b_entries:
        session.merge(
            GSTR2BEntryRow(
                gstr2b_id=entry.gstr2b_id,
                shop_id=resolved_shop_id,
                supplier_gstin=entry.supplier_gstin,
                supplier_name=entry.supplier_name,
                invoice_number=entry.invoice_number,
                invoice_date=entry.invoice_date,
                taxable_value=entry.taxable_value,
                cgst=entry.cgst,
                sgst=entry.sgst,
                igst=entry.igst,
                invoice_value=entry.invoice_value,
            )
        )

    session.commit()
    return {
        "suppliers": len(suppliers),
        "bills": len(raw_bills),
        "line_items": total_items,
        "ledger_entries": len(ledger_entries),
        "payments": len(payments),
        "gstr2b_entries": len(gstr2b_entries),
    }
