"""Migration 0015 on a database of its own (SAPS-55 §3.6, §4, EC-10): waiting invoices and old approvals."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import alembic

pytestmark = pytest.mark.integration

INVOICE = (
    "INSERT INTO invoice (id, tenant_id, status, currency, uploaded_by, channel, file_name, "
    "file_content_type, file_size_bytes, file_sha256, file_storage_key, idempotency_key) "
    "VALUES (:i, :t, :s, 'USD', :u, 'UPLOAD', 'a.pdf', 'application/pdf', 1, repeat('a', 64), :k, :k)"
)


async def test_waiting_invoices_start_at_level_one_and_old_approvals_are_level_one(database_url: str) -> None:
    name = f"migration_{uuid.uuid4().hex[:8]}"
    admin = create_async_engine(database_url, isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = make_url(database_url).set(database=name).render_as_string(hide_password=False)
    engine = create_async_engine(url)
    tenant, user = uuid.uuid4(), uuid.uuid4()
    waiting, posted, approval = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    try:
        assert alembic(url, "upgrade", "0014").returncode == 0
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO tenant (id, name, code, is_active) VALUES (:t, 'Before', 'before', true)"),
                {"t": tenant},
            )
            await conn.execute(
                text(
                    "INSERT INTO user_account (id, tenant_id, username, display_name, role, is_active) "
                    "VALUES (:u, :t, 'm@before.example.com', 'M', 'ACCOUNTING_MANAGER', true)"
                ),
                {"u": user, "t": tenant},
            )
            await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
            for invoice, status in ((waiting, "PENDING_APPROVAL"), (posted, "POSTED")):
                await conn.execute(
                    text(INVOICE), {"i": invoice, "t": tenant, "u": user, "s": status, "k": str(invoice)}
                )
            await conn.execute(
                text(
                    "INSERT INTO approval (id, tenant_id, invoice_id, decided_by, decision, decided_at) "
                    "VALUES (:a, :t, :i, :u, 'APPROVED', now())"
                ),
                {"a": approval, "t": tenant, "i": posted, "u": user},
            )
        up = alembic(url, "upgrade", "0015")
        assert up.returncode == 0, up.stderr

        async with engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
            levels = dict(
                (
                    await conn.execute(
                        text("SELECT id, approval_level FROM invoice WHERE tenant_id = :t"), {"t": tenant}
                    )
                ).all()
            )
            row = (
                await conn.execute(
                    text("SELECT level, as_fallback FROM approval WHERE id = :a"), {"a": approval}
                )
            ).one()
            snapshots = (
                await conn.execute(text("SELECT count(*) FROM invoice WHERE approval_route IS NOT NULL"))
            ).scalar_one()
        assert levels == {
            waiting: 1,
            posted: None,
        }  # EC-10: waiting invoices follow the default route at level 1
        assert tuple(row) == (1, False) and snapshots == 0

        assert alembic(url, "downgrade", "0014").returncode == 0
        assert alembic(url, "upgrade", "0015").returncode == 0
    finally:
        await engine.dispose()
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await admin.dispose()
