"""Approval routes with several levels per company (SAPS-55, DEC-077 to DEC-079).

New tables `approval_route` and `approval_route_approver` with row-level security like other tenant tables
(SAPS-41). The invoice keeps a snapshot of its route and the level waiting for a decision; an approval
records its level.
Invoices already waiting follow the default route at level 1 (EC-10).

Revision ID: 0015
Revises: 0014
Create Date: 2027-03-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CURRENT_TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
ROLES = ("saps_app", "saps_system")
NEW_TABLES = ("approval_route", "approval_route_approver")


def _audit_columns() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(100), server_default="system", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_by", sa.String(100), server_default="system", nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "approval_route",
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenant.id"), primary_key=True),
        sa.Column("invoice_type", sa.String(30), primary_key=True),
        *_audit_columns(),
        sa.CheckConstraint(
            "invoice_type IN ('NON_TRADE_PO', 'NON_PO')", name="ck_approval_route_invoice_type"
        ),
    )
    op.create_table(
        "approval_route_approver",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenant.id"), nullable=False),
        sa.Column("invoice_type", sa.String(30), nullable=False),
        sa.Column("level_number", sa.SmallInteger(), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("user_account.id"), nullable=False),
        *_audit_columns(),
        sa.UniqueConstraint("tenant_id", "invoice_type", "user_id", name="uq_approval_route_approver_user"),
        sa.CheckConstraint("level_number BETWEEN 1 AND 5", name="ck_approval_route_approver_level"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_type"],
            ["approval_route.tenant_id", "approval_route.invoice_type"],
            name="fk_approval_route_approver_route",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_approval_route_approver_tenant_id", "approval_route_approver", ["tenant_id"])
    for table in NEW_TABLES:
        for role in ROLES:
            op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {role}")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            f"USING (tenant_id = {CURRENT_TENANT}) WITH CHECK (tenant_id = {CURRENT_TENANT})"
        )

    op.add_column("invoice", sa.Column("approval_route", postgresql.JSONB(), nullable=True))
    op.add_column("invoice", sa.Column("approval_level", sa.SmallInteger(), nullable=True))
    op.add_column("approval", sa.Column("level", sa.SmallInteger(), server_default="1", nullable=False))
    op.add_column("approval", sa.Column("as_fallback", sa.Boolean(), server_default="false", nullable=False))
    op.create_unique_constraint("uq_approval_invoice_level", "approval", ["invoice_id", "level"])
    # EC-10: invoices waiting now follow the default route (null snapshot) at level 1. The table owner is
    # subject to FORCE ROW LEVEL SECURITY: work company by company under its own setting.
    op.execute(
        """
        DO $$
        DECLARE t uuid;
        BEGIN
            FOR t IN SELECT id FROM tenant LOOP
                PERFORM set_config('app.tenant_id', t::text, true);
                UPDATE invoice SET approval_level = 1 WHERE status = 'PENDING_APPROVAL';
            END LOOP;
            PERFORM set_config('app.tenant_id', '', true);
        END $$
        """
    )


def downgrade() -> None:
    op.drop_constraint("uq_approval_invoice_level", "approval", type_="unique")
    op.drop_column("approval", "as_fallback")
    op.drop_column("approval", "level")
    op.drop_column("invoice", "approval_level")
    op.drop_column("invoice", "approval_route")
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.drop_table(table)
