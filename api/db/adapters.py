"""Adapters converting ORM rows into the exact Pydantic models validators expect."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from api.db.models import (
    BillRow,
    GSTR2BEntryRow,
    LedgerEntryRow,
    PaymentRow,
    SupplierRow,
)
from data_gen.models import GSTR2BEntry, LedgerEntry, Payment, Supplier
from validators.models import NormalizedBill, NormalizedLineItem


def suppliers_from_db(rows: Sequence[SupplierRow]) -> list[Supplier]:
    """Convert SupplierRow records into data_gen.models.Supplier instances."""
    return [
        Supplier(
            supplier_id=r.supplier_id,
            name=r.name,
            gstin=r.gstin,
            state_code=r.state_code,
            state_name=r.state_name,
            credit_days=r.credit_days,  # type: ignore[arg-type]
            address=r.address,
            layout_id=r.layout_id,
        )
        for r in rows
    ]


def bills_from_db(rows: Sequence[BillRow]) -> list[NormalizedBill]:
    """Convert BillRow records into validators.models.NormalizedBill instances."""
    bills: list[NormalizedBill] = []
    for r in rows:
        sorted_items = sorted(r.items, key=lambda it: it.item_index)
        items = [
            NormalizedLineItem(
                description=it.description,
                hsn_code=it.hsn_code,
                quantity=it.quantity,
                unit_price=it.unit_price,
                taxable_value=it.taxable_value,
                gst_rate=it.gst_rate,
                cgst=it.cgst,
                sgst=it.sgst,
                igst=it.igst,
                line_total=it.line_total,
            )
            for it in sorted_items
        ]
        bills.append(
            NormalizedBill(
                bill_id=r.bill_id,
                pdf_filename=r.source_file,
                invoice_number=r.invoice_number,
                bill_date=r.bill_date,
                due_date=r.due_date,
                supplier_id=r.supplier_id,
                supplier_name=r.supplier_name,
                supplier_gstin=r.supplier_gstin,
                supplier_state_code=r.supplier_state_code,
                items=items,
                subtotal=r.subtotal,
                cgst_total=r.cgst_total,
                sgst_total=r.sgst_total,
                igst_total=r.igst_total,
                tax_total=r.tax_total,
                grand_total=r.grand_total,
            )
        )
    return bills


def ledger_entries_from_db(rows: Sequence[LedgerEntryRow]) -> list[LedgerEntry]:
    """Convert LedgerEntryRow records into data_gen.models.LedgerEntry instances."""
    return [
        LedgerEntry(
            ledger_id=r.ledger_id,
            bill_id=r.bill_id,
            invoice_number=r.invoice_number,
            supplier_id=r.supplier_id,
            entry_date=r.entry_date,
            due_date=r.due_date,
            amount=r.amount,
            paid_amount=r.paid_amount,
            status=r.status,  # type: ignore[arg-type]
        )
        for r in rows
    ]


def payments_from_db(rows: Sequence[PaymentRow]) -> list[Payment]:
    """Convert PaymentRow records into data_gen.models.Payment instances."""
    return [
        Payment(
            payment_id=r.payment_id,
            bill_id=r.bill_id,
            supplier_id=r.supplier_id,
            payment_date=r.payment_date,
            amount=r.amount,
            mode=r.mode,  # type: ignore[arg-type]
            reference=r.reference,
        )
        for r in rows
    ]


def gstr2b_entries_from_db(rows: Sequence[GSTR2BEntryRow]) -> list[GSTR2BEntry]:
    """Convert GSTR2BEntryRow records into data_gen.models.GSTR2BEntry instances."""
    return [
        GSTR2BEntry(
            gstr2b_id=r.gstr2b_id,
            supplier_gstin=r.supplier_gstin,
            supplier_name=r.supplier_name,
            invoice_number=r.invoice_number,
            invoice_date=r.invoice_date,
            taxable_value=r.taxable_value,
            cgst=r.cgst,
            sgst=r.sgst,
            igst=r.igst,
            invoice_value=r.invoice_value,
        )
        for r in rows
    ]


def load_validation_inputs_from_db(session: Session, shop_id: int) -> dict[str, Any]:
    """Load all five validator inputs for a single shop_id from PostgreSQL via adapters."""
    sup_rows = session.scalars(
        select(SupplierRow)
        .where(SupplierRow.shop_id == shop_id)
        .order_by(SupplierRow.supplier_id)
    ).all()
    bill_rows = session.scalars(
        select(BillRow)
        .options(selectinload(BillRow.items))
        .where(BillRow.shop_id == shop_id)
        .order_by(BillRow.bill_id)
    ).all()
    led_rows = session.scalars(
        select(LedgerEntryRow)
        .where(LedgerEntryRow.shop_id == shop_id)
        .order_by(LedgerEntryRow.ledger_id)
    ).all()
    pay_rows = session.scalars(
        select(PaymentRow)
        .where(PaymentRow.shop_id == shop_id)
        .order_by(PaymentRow.payment_id)
    ).all()
    g2b_rows = session.scalars(
        select(GSTR2BEntryRow)
        .where(GSTR2BEntryRow.shop_id == shop_id)
        .order_by(GSTR2BEntryRow.gstr2b_id)
    ).all()
    return {
        "suppliers": suppliers_from_db(sup_rows),
        "bills": bills_from_db(bill_rows),
        "ledger_entries": ledger_entries_from_db(led_rows),
        "payments": payments_from_db(pay_rows),
        "gstr2b_entries": gstr2b_entries_from_db(g2b_rows),
    }
