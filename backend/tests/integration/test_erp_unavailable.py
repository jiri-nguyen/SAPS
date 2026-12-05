"""Integration: the ERP cannot be reached or rejects a posting (SAPS-48 TS-07, TS-08, TS-09)."""

import uuid
from typing import Any

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.orm import selectinload

from saps.adapters.persistence.db import dispose_engines, session_factory
from saps.adapters.persistence.models import Invoice
from saps.api.deps import erp_data
from saps.config import get_settings
from saps.domain.invoices import ExceptionCode, InvoiceStatus
from saps.ports.erp import ErpUnavailableError
from saps.ports.erp_posting import PostingRejectedError, PostingRequest, PostingResult
from tests.fakes import MemoryQueue
from tests.integration.api_world import Api
from tests.integration.db_urls import use_database
from tests.integration.pipeline import FIXTURES, new_tenant, process, uploaded

pytestmark = pytest.mark.integration

DS01 = FIXTURES / "ds-01/invoices/ds-01-trade-po.pdf"
DS08 = "ds-08/invoices/ds-08-non-po.pdf"
BR06 = "The ERP cannot be reached. Try again in a few minutes."


class DownErp:
    """An ERP Data Port whose MuleSoft cannot be reached (EC-02)."""

    async def _fail(self, *_: Any) -> Any:
        raise ErpUnavailableError("MuleSoft tool failed: ConnectError")

    get_purchase_orders = get_goods_receipt_lines = get_purchasing_info_records = _fail

    async def get_accounting_values(self, company_code: str) -> Any:
        return await self._fail(company_code)


class RejectingPort:
    async def post(self, request: PostingRequest) -> PostingResult:
        raise PostingRejectedError("Vendor blocked")


async def _status(engine: AsyncEngine, invoice_id: uuid.UUID) -> InvoiceStatus:
    async with session_factory(engine)() as session:
        return (await session.get_one(Invoice, invoice_id)).status


async def test_processing_is_retried_then_ex1_and_rematch_stays_in_matching(
    engine: AsyncEngine, database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:  # TS-07, BR-05
    from saps.worker import jobs

    tenant = await new_tenant(engine)
    invoice_id = await uploaded(engine, DS01, tenant)
    use_database(monkeypatch, database_url)
    monkeypatch.setattr(jobs, "erp_data_adapter", lambda settings: DownErp())
    get_settings.cache_clear()
    try:
        with pytest.raises(ErpUnavailableError):  # Dramatiq retries the job with back-off
            await jobs.run_processing(invoice_id, tenant[0], MemoryQueue())
        assert await _status(engine, invoice_id) is InvoiceStatus.UPLOADED  # rolled back
        assert await jobs.run_failure(invoice_id, "ErpUnavailableError: MuleSoft", tenant[0])  # last retry
        async with session_factory(engine)() as session:
            invoice = await session.get_one(Invoice, invoice_id, options=[selectinload(Invoice.exceptions)])
            assert invoice.status is InvoiceStatus.EXCEPTION
            assert [e.code for e in invoice.exceptions] == [ExceptionCode.EX1]
        matching = await uploaded(engine, DS01, tenant)
        assert await process(engine, matching) is not None  # extracted and matched with the dummy ERP
        async with session_factory(engine)() as session, session.begin():
            await session.execute(
                update(Invoice).where(Invoice.id == matching).values(status=InvoiceStatus.MATCHING)
            )
        with pytest.raises(ErpUnavailableError):
            await jobs.run_matching(matching, tenant[0], MemoryQueue())
        assert await _status(engine, matching) is InvoiceStatus.MATCHING  # left for the sweeper (SAPS-37)
    finally:
        await dispose_engines()
        get_settings.cache_clear()


async def test_a_rejected_posting_stays_in_posting(
    engine: AsyncEngine, database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:  # TS-08, BR-09
    from saps.worker import jobs

    tenant = await new_tenant(engine)
    invoice_id = await uploaded(engine, DS01, tenant)
    outcome = await process(engine, invoice_id)
    assert outcome is not None and outcome.matching is not None
    assert outcome.matching.status is InvoiceStatus.POSTING
    use_database(monkeypatch, database_url)
    monkeypatch.setattr(jobs, "erp_posting_adapter", lambda settings: RejectingPort())
    get_settings.cache_clear()
    try:
        assert await jobs.run_posting(invoice_id, tenant[0]) is None  # no exception: not retried
    finally:
        await dispose_engines()
        get_settings.cache_clear()
    assert await _status(engine, invoice_id) is InvoiceStatus.POSTING


async def test_the_api_answers_503_and_saves_nothing(api: Api) -> None:  # TS-09, BR-06, EC-05
    invoice_id = await api.sample(DS08)
    assert (await api.claim("alice", invoice_id)).status_code == 200
    before = await api.get(invoice_id)
    line = before["lines"][0]
    keys = ("lineNumber", "description", "poNumber", "poLineNumber", "quantity", "unitPrice", "lineAmount")
    body = {"lines": [{**{k: line[k] for k in keys}, "glAccount": "640000", "costCenter": "CC-1000"}]}
    api.app.dependency_overrides[erp_data] = DownErp
    values = await api.request("alice", "GET", "/v1/accounting-values")
    assert values.status_code == 503 and values.json()["detail"] == BR06
    assert values.headers["content-type"] == "application/problem+json"
    saved = await api.update("alice", invoice_id, body)
    assert saved.status_code == 503 and saved.json()["detail"] == BR06
    after = await api.get(invoice_id)
    assert after["lines"][0]["glAccount"] == line["glAccount"] and after["status"] == before["status"]
