"""Initial Stage 5a schema and pgvector extension.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "suppliers",
        sa.Column("supplier_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("gstin", sa.String(length=32), nullable=False),
        sa.Column("state_code", sa.String(length=8), nullable=False),
        sa.Column("state_name", sa.String(length=100), nullable=False),
        sa.Column("credit_days", sa.Integer(), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("layout_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("supplier_id"),
    )

    op.create_table(
        "bills",
        sa.Column("bill_id", sa.String(length=64), nullable=False),
        sa.Column("source_file", sa.String(length=512), nullable=True),
        sa.Column("file_hash", sa.String(length=64), nullable=True),
        sa.Column("invoice_number", sa.String(length=128), nullable=False),
        sa.Column("bill_date", sa.Date(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("supplier_id", sa.String(length=64), nullable=True),
        sa.Column("supplier_name", sa.String(length=255), nullable=False),
        sa.Column("supplier_gstin", sa.String(length=32), nullable=False),
        sa.Column("supplier_state_code", sa.String(length=8), nullable=True),
        sa.Column("buyer_gstin", sa.String(length=32), nullable=True),
        sa.Column("subtotal", sa.Float(), nullable=True),
        sa.Column("cgst_total", sa.Float(), nullable=True),
        sa.Column("sgst_total", sa.Float(), nullable=True),
        sa.Column("igst_total", sa.Float(), nullable=True),
        sa.Column("tax_total", sa.Float(), nullable=True),
        sa.Column("grand_total", sa.Float(), nullable=True),
        sa.Column("confidences", JSON_TYPE, nullable=False),
        sa.Column("possibly_misread", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("extraction_mode", sa.String(length=32), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.supplier_id"]),
        sa.PrimaryKeyConstraint("bill_id"),
    )
    op.create_index("ix_bills_bill_date", "bills", ["bill_date"])
    op.create_index("ix_bills_supplier_id", "bills", ["supplier_id"])

    op.create_table(
        "line_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("bill_id", sa.String(length=64), nullable=False),
        sa.Column("item_index", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("hsn_code", sa.String(length=32), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=True),
        sa.Column("unit_price", sa.Float(), nullable=True),
        sa.Column("taxable_value", sa.Float(), nullable=True),
        sa.Column("gst_rate", sa.Float(), nullable=True),
        sa.Column("cgst", sa.Float(), nullable=True),
        sa.Column("sgst", sa.Float(), nullable=True),
        sa.Column("igst", sa.Float(), nullable=True),
        sa.Column("line_total", sa.Float(), nullable=True),
        sa.Column("confidences", JSON_TYPE, nullable=False),
        sa.ForeignKeyConstraint(["bill_id"], ["bills.bill_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_line_items_bill_id", "line_items", ["bill_id"])

    op.create_table(
        "ledger_entries",
        sa.Column("ledger_id", sa.String(length=64), nullable=False),
        sa.Column("bill_id", sa.String(length=64), nullable=True),
        sa.Column("invoice_number", sa.String(length=128), nullable=False),
        sa.Column("supplier_id", sa.String(length=64), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("paid_amount", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.supplier_id"]),
        sa.PrimaryKeyConstraint("ledger_id"),
    )
    op.create_index("ix_ledger_entries_bill_id", "ledger_entries", ["bill_id"])
    op.create_index("ix_ledger_entries_supplier_id", "ledger_entries", ["supplier_id"])

    op.create_table(
        "payments",
        sa.Column("payment_id", sa.String(length=64), nullable=False),
        sa.Column("bill_id", sa.String(length=64), nullable=False),
        sa.Column("supplier_id", sa.String(length=64), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("reference", sa.String(length=128), nullable=False),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.supplier_id"]),
        sa.PrimaryKeyConstraint("payment_id"),
    )
    op.create_index("ix_payments_bill_id", "payments", ["bill_id"])
    op.create_index("ix_payments_supplier_id", "payments", ["supplier_id"])

    op.create_table(
        "gstr2b_entries",
        sa.Column("gstr2b_id", sa.String(length=64), nullable=False),
        sa.Column("supplier_gstin", sa.String(length=32), nullable=False),
        sa.Column("supplier_name", sa.String(length=255), nullable=False),
        sa.Column("invoice_number", sa.String(length=128), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("taxable_value", sa.Float(), nullable=False),
        sa.Column("cgst", sa.Float(), nullable=False),
        sa.Column("sgst", sa.Float(), nullable=False),
        sa.Column("igst", sa.Float(), nullable=False),
        sa.Column("invoice_value", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("gstr2b_id"),
    )

    op.create_table(
        "findings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("error_type", sa.String(length=64), nullable=False),
        sa.Column("record_ids", JSON_TYPE, nullable=False),
        sa.Column("record_ids_key", sa.String(length=512), nullable=False),
        sa.Column("evidence", JSON_TYPE, nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "error_type", "record_ids_key", name="uq_findings_error_type_records"
        ),
    )
    op.create_index("ix_findings_error_type", "findings", ["error_type"])
    op.create_index("ix_findings_status", "findings", ["status"])

    op.create_table(
        "agent_runs",
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("route", sa.String(length=32), nullable=False),
        sa.Column("report", sa.Text(), nullable=False),
        sa.Column("citations", JSON_TYPE, nullable=False),
        sa.Column("flags", JSON_TYPE, nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("thread_id"),
    )


def downgrade() -> None:
    op.drop_table("agent_runs")
    op.drop_index("ix_findings_status", table_name="findings")
    op.drop_index("ix_findings_error_type", table_name="findings")
    op.drop_table("findings")
    op.drop_table("gstr2b_entries")
    op.drop_index("ix_payments_supplier_id", table_name="payments")
    op.drop_index("ix_payments_bill_id", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_ledger_entries_supplier_id", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_bill_id", table_name="ledger_entries")
    op.drop_table("ledger_entries")
    op.drop_index("ix_line_items_bill_id", table_name="line_items")
    op.drop_table("line_items")
    op.drop_index("ix_bills_supplier_id", table_name="bills")
    op.drop_index("ix_bills_bill_date", table_name="bills")
    op.drop_table("bills")
    op.drop_table("suppliers")
