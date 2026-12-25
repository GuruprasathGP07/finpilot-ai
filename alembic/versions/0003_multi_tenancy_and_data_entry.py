"""Stage 10 per-shop isolation (shop_id), bill edit tracking, supplier active flag, and audit details.

Revision ID: 0003_multi_tenancy_and_data_entry
Revises: 0002_auth_and_accounts
Create Date: 2026-12-25
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_multi_tenancy_data_entry"
down_revision: str | None = "0002_auth_and_accounts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

TENANT_TABLES = (
    "suppliers",
    "bills",
    "line_items",
    "ledger_entries",
    "payments",
    "gstr2b_entries",
    "findings",
    "agent_runs",
)


def upgrade() -> None:
    # 1. Extend shops table
    op.add_column("shops", sa.Column("gstin", sa.String(length=32), nullable=True))
    op.add_column(
        "shops",
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "shops",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    # Mark the initial seeded demo shop (id=1) as is_demo=true
    op.execute("UPDATE shops SET is_demo = TRUE WHERE id = (SELECT MIN(id) FROM shops)")

    # 2. Extend audit_log with shop_id and details
    op.add_column("audit_log", sa.Column("shop_id", sa.Integer(), nullable=True))
    op.add_column("audit_log", sa.Column("details", JSON_TYPE, nullable=True))
    op.create_foreign_key(
        "fk_audit_log_shop_id",
        "audit_log",
        "shops",
        ["shop_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_audit_log_shop_id", "audit_log", ["shop_id"])
    op.execute(
        "UPDATE audit_log a SET shop_id = u.shop_id FROM users u WHERE a.user_id = u.id"
    )

    # 3. Add nullable shop_id to all 8 operational tables, backfill to demo shop, then set NOT NULL
    for tbl in TENANT_TABLES:
        op.add_column(tbl, sa.Column("shop_id", sa.Integer(), nullable=True))
        op.execute(f"UPDATE {tbl} SET shop_id = (SELECT MIN(id) FROM shops) WHERE shop_id IS NULL")
        op.alter_column(tbl, "shop_id", nullable=False)
        op.create_foreign_key(
            f"fk_{tbl}_shop_id",
            tbl,
            "shops",
            ["shop_id"],
            ["id"],
        )
        op.create_index(f"ix_{tbl}_shop_id", tbl, ["shop_id"])

    # 4. Suppliers: is_active + unique (shop_id, gstin)
    op.add_column(
        "suppliers",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_unique_constraint("uq_suppliers_shop_gstin", "suppliers", ["shop_id", "gstin"])

    # 5. Bills: edit tracking + composite index (non-unique so exact_duplicate bills remain storable)
    op.add_column("bills", sa.Column("original_extracted", JSON_TYPE, nullable=True))
    op.add_column("bills", sa.Column("edited_by_user_id", sa.Integer(), nullable=True))
    op.add_column(
        "bills", sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "bills",
        sa.Column("edit_history", JSON_TYPE, nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.create_foreign_key(
        "fk_bills_edited_by_user_id",
        "bills",
        "users",
        ["edited_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_bills_shop_supplier_invoice",
        "bills",
        ["shop_id", "supplier_id", "invoice_number"],
    )

    # 6. GSTR-2B: unique (shop_id, supplier_gstin, invoice_number)
    op.create_unique_constraint(
        "uq_gstr2b_shop_gstin_invoice",
        "gstr2b_entries",
        ["shop_id", "supplier_gstin", "invoice_number"],
    )

    # 7. Findings: replace global unique key with shop-scoped unique key
    op.drop_constraint("uq_findings_error_type_records", "findings", type_="unique")
    op.create_unique_constraint(
        "uq_findings_shop_error_type_records",
        "findings",
        ["shop_id", "error_type", "record_ids_key"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_findings_shop_error_type_records", "findings", type_="unique")
    op.create_unique_constraint(
        "uq_findings_error_type_records",
        "findings",
        ["error_type", "record_ids_key"],
    )
    op.drop_constraint("uq_gstr2b_shop_gstin_invoice", "gstr2b_entries", type_="unique")
    op.drop_index("ix_bills_shop_supplier_invoice", table_name="bills")
    op.drop_constraint("fk_bills_edited_by_user_id", "bills", type_="foreignkey")
    op.drop_column("bills", "edit_history")
    op.drop_column("bills", "edited_at")
    op.drop_column("bills", "edited_by_user_id")
    op.drop_column("bills", "original_extracted")
    op.drop_constraint("uq_suppliers_shop_gstin", "suppliers", type_="unique")
    op.drop_column("suppliers", "is_active")

    for tbl in reversed(TENANT_TABLES):
        op.drop_index(f"ix_{tbl}_shop_id", table_name=tbl)
        op.drop_constraint(f"fk_{tbl}_shop_id", tbl, type_="foreignkey")
        op.drop_column(tbl, "shop_id")

    op.drop_index("ix_audit_log_shop_id", table_name="audit_log")
    op.drop_constraint("fk_audit_log_shop_id", "audit_log", type_="foreignkey")
    op.drop_column("audit_log", "details")
    op.drop_column("audit_log", "shop_id")

    op.drop_column("shops", "created_at")
    op.drop_column("shops", "is_demo")
    op.drop_column("shops", "gstin")
