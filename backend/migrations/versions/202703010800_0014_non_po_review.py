"""Human review of non-PO invoices (SAPS-50, DEC-074, DEC-075).

Adds the accounting assignment of an invoice line (GL account, cost center) and the reasons an invoice waits for the
Accounting Manager.

Revision ID: 0014
Revises: 0013
Create Date: 2027-03-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("invoice_line", sa.Column("gl_account", sa.String(20), nullable=True))
    op.add_column("invoice_line", sa.Column("cost_center", sa.String(20), nullable=True))
    op.add_column("invoice", sa.Column("approval_reasons", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("invoice", "approval_reasons")
    op.drop_column("invoice_line", "cost_center")
    op.drop_column("invoice_line", "gl_account")
