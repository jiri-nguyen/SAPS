"""SAPS-48 unit tests: MuleSoft MCP ERP Adapter (TS-01 to TS-03), MuleSoft Posting Adapter (TS-04)."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from typing import Any

import httpx
import httpx2
import pytest
from mcp.types import CallToolResult, ListToolsResult, Tool

from saps.adapters.erp import factory
from saps.adapters.erp.mock_posting import MockErpPostingAdapter
from saps.adapters.erp.mulesoft_mcp import MuleSoftMcpErpAdapter, _is_unauthorized
from saps.adapters.erp.mulesoft_posting import MuleSoftPostingAdapter
from saps.config import Settings
from saps.domain.matching import GoodsReceiptLine, PurchaseOrder, PurchaseOrderLine, PurchasingInfoRecord
from saps.domain.non_po_review import AccountingValue
from saps.ports.erp import ErpUnavailableError
from saps.ports.erp_posting import PostingLine, PostingRejectedError, PostingRequest

OBJECT = {"type": "object"}
PO = {
    "poNumber": "1000001",
    "vendorCode": "V100",
    "currency": "USD",
    "status": "CLOSED",
    "poDate": "2027-01-15",
    "lines": [
        {
            "lineNumber": 1,
            "description": "Paper",
            "orderedQuantity": "10",
            "unitPrice": "2.50",
            "materialNumber": None,
        }
    ],
}
ANSWERS: dict[str, dict[str, Any]] = {
    "get_purchase_orders": {"purchaseOrders": [PO]},
    "get_goods_receipt_lines": {
        "goodsReceiptLines": [
            {
                "grNumber": "GR1",
                "poNumber": "0100001",
                "poLineNumber": 2,
                "receivedQuantity": "4",
                "doNumber": "DO1",
            }
        ]
    },
    "get_purchasing_info_records": {
        "purchasingInfoRecords": [
            {
                "vendorCode": "V1",
                "materialNumber": "M1",
                "unitPrice": "1.10",
                "validFrom": "2027-01-01",
                "validTo": None,
            }
        ]
    },
    "get_accounting_values": {
        "glAccounts": [{"code": "6100", "name": "Office"}, {"code": "6000", "name": "Rent"}],
        "costCenters": [{"code": "CC1", "name": "Admin"}],
    },
}


class FakeClient:
    """Stands in for `mcp.Client`; counts the calls."""

    def __init__(self, world: World) -> None:
        self._world = world

    async def list_tools(self) -> ListToolsResult:
        self._world.lists += 1
        return ListToolsResult(
            tools=[
                Tool(name=name, input_schema=OBJECT, output_schema=self._world.schemas.get(name, OBJECT))
                for name in self._world.tools
            ]
        )

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> CallToolResult:
        self._world.calls.append((name, arguments or {}))
        if self._world.delay:
            await asyncio.sleep(self._world.delay)
        if self._world.error:
            raise self._world.error
        return CallToolResult(
            content=[], structured_content=self._world.answers.get(name), is_error=self._world.is_error
        )


class World:
    def __init__(self) -> None:
        self.tools = list(ANSWERS)
        self.schemas: dict[str, dict[str, Any] | None] = {}
        self.answers: dict[str, dict[str, Any] | None] = dict(ANSWERS)
        self.is_error = False
        self.error: BaseException | None = None
        self.delay = 0.0
        self.lists = 0
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.now = 0.0

    def adapter(self, timeout: float = 5, cache_seconds: float = 300) -> MuleSoftMcpErpAdapter:
        @asynccontextmanager
        async def open_client() -> AsyncIterator[FakeClient]:
            yield FakeClient(self)

        return MuleSoftMcpErpAdapter(
            "http://mule/mcp", "token", timeout, cache_seconds, open_client, clock=lambda: self.now
        )


async def test_each_method_maps_its_tool_result() -> None:  # TS-01
    world = World()
    adapter = world.adapter()
    orders = await adapter.get_purchase_orders("vn", ["1000001", "1000001"])
    assert orders == {
        "1000001": PurchaseOrder(
            "1000001",
            "V100",
            "USD",
            {1: PurchaseOrderLine(1, "Paper", Decimal(10), Decimal("2.50"), None)},
            False,
            date(2027, 1, 15),
        )
    }
    assert world.calls[0] == ("get_purchase_orders", {"companyCode": "vn", "poNumbers": ["1000001"]})
    assert await adapter.get_goods_receipt_lines("vn", ["0100001"]) == [
        GoodsReceiptLine("GR1", "0100001", 2, Decimal(4), "DO1")
    ]
    assert await adapter.get_purchasing_info_records("vn", [("V1", "M1")]) == [
        PurchasingInfoRecord("V1", "M1", Decimal("1.10"), date(2027, 1, 1), None)
    ]
    assert world.calls[-1][1] == {
        "companyCode": "vn",
        "items": [{"vendorCode": "V1", "materialNumber": "M1"}],
    }
    values = await adapter.get_accounting_values("vn")
    assert values.gl_accounts == (AccountingValue("6000", "Rent"), AccountingValue("6100", "Office"))
    assert values.cost_center_codes == {"CC1"}


async def test_no_call_without_keys_and_chunks_of_fifty() -> None:  # BR-03
    world = World()
    adapter = world.adapter()
    assert await adapter.get_purchase_orders("vn", []) == {}
    assert await adapter.get_goods_receipt_lines("vn", []) == []
    assert await adapter.get_purchasing_info_records("vn", []) == []
    assert world.calls == []
    await adapter.get_purchase_orders("vn", [f"1{n:06d}" for n in range(51)])
    assert [len(args["poNumbers"]) for _, args in world.calls] == [50, 1]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda w: setattr(w, "is_error", True), "erp_tool_invalid"),
        (lambda w: w.answers.update(get_accounting_values=None), "erp_tool_invalid"),
        (lambda w: w.schemas.update(get_accounting_values={"type": "array"}), "erp_tool_invalid"),
        (lambda w: w.schemas.update(get_accounting_values=None), "erp_tool_invalid"),
        (lambda w: w.schemas.update(get_accounting_values={"type": 5}), "erp_tool_invalid"),
        (lambda w: w.tools.remove("get_accounting_values"), "erp_tool_invalid"),
        (lambda w: setattr(w, "error", httpx2.ConnectError("refused")), "erp_unavailable"),
        (lambda w: setattr(w, "delay", 1.0), "erp_unavailable"),
        (
            lambda w: setattr(
                w,
                "error",
                ExceptionGroup(
                    "task group",
                    [
                        httpx2.HTTPStatusError(
                            "401",
                            request=httpx2.Request("POST", "http://mule/mcp"),
                            response=httpx2.Response(401),
                        )
                    ],
                ),
            ),
            "erp_auth_failed",
        ),
    ],
)
async def test_failures_raise_erp_unavailable(
    change: Any, message: str, caplog: pytest.LogCaptureFixture
) -> None:  # TS-02, EC-03, EC-04
    world = World()
    change(world)
    with pytest.raises(ErpUnavailableError):
        await world.adapter(timeout=0.05).get_accounting_values("vn")
    assert message in caplog.messages


def test_unauthorized_is_found_in_the_cause_chain() -> None:
    response = httpx2.Response(401, request=httpx2.Request("POST", "http://mule/mcp"))
    try:
        try:
            raise httpx2.HTTPStatusError("401", request=response.request, response=response)
        except httpx2.HTTPStatusError as inner:
            raise RuntimeError("wrapped") from inner
    except RuntimeError as outer:
        assert _is_unauthorized(outer)
    assert not _is_unauthorized(RuntimeError("other"))


async def test_tool_list_and_validators_are_reused(caplog: pytest.LogCaptureFixture) -> None:  # TS-01
    caplog.set_level("INFO")
    world = World()
    adapter = world.adapter()
    await adapter.get_purchase_orders("vn", ["1000001"])
    await adapter.get_purchase_orders("vn", ["1000001"])
    assert len(adapter._validators) == 1
    assert caplog.messages.count("erp_tool_called") == 2


async def test_accounting_values_are_cached_per_company() -> None:  # TS-03, BR-07
    world = World()
    adapter = world.adapter(cache_seconds=300)
    await adapter.get_accounting_values("vn")
    world.now = 299
    await adapter.get_accounting_values("vn")
    await adapter.get_accounting_values("sg")
    assert [args["companyCode"] for _, args in world.calls] == ["vn", "sg"]
    world.now = 301
    await adapter.get_accounting_values("vn")
    assert len(world.calls) == 3


def _request() -> PostingRequest:
    return PostingRequest(
        uuid.UUID("00000000-0000-0000-0000-000000000001"),
        "vn",
        "V100",
        "INV-1",
        date(2027, 3, 1),
        "USD",
        Decimal("100.00"),
        None,
        Decimal("100.00"),
        [PostingLine(1, None, None, None, None, None, Decimal("100.00"), "6100", "CC1")],
    )


def _posting(handler: Any) -> MuleSoftPostingAdapter:
    return MuleSoftPostingAdapter("http://mule/api/", "token", 5, httpx.MockTransport(handler))


async def test_posting_sends_the_invoice_with_its_key(caplog: pytest.LogCaptureFixture) -> None:  # TS-04
    caplog.set_level("INFO")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201 if len(seen) == 1 else 200, json={"documentNumber": "MULE-1"})

    adapter = _posting(handler)
    assert (await adapter.post(_request())).document_number == "MULE-1"
    assert (await adapter.post(_request())).document_number == "MULE-1"
    request = seen[0]
    assert str(request.url) == "http://mule/api/v1/supplier-invoices"
    assert request.headers["Idempotency-Key"] == "00000000-0000-0000-0000-000000000001"
    assert request.headers["Authorization"] == "Bearer token"
    body = httpx.Response(200, content=request.content).json()
    assert body["totalAmount"] == "100.00" and body["taxAmount"] is None
    assert body["lines"][0] == {
        "lineNumber": 1,
        "poNumber": None,
        "poLineNumber": None,
        "doNumber": None,
        "quantity": None,
        "unitPrice": None,
        "lineAmount": "100.00",
        "glAccount": "6100",
        "costCenter": "CC1",
    }
    assert caplog.messages.count("posting_retried") == 1


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(503),
        httpx.Response(401),
        httpx.Response(201, json={"other": 1}),
        httpx.Response(201, text="not json"),
        httpx.ReadTimeout("slow"),
    ],
)
async def test_posting_failures_can_be_retried(answer: Any) -> None:  # TS-04, BR-08
    def handler(_: httpx.Request) -> httpx.Response:
        if isinstance(answer, Exception):
            raise answer
        return answer  # type: ignore[no-any-return]

    with pytest.raises(ErpUnavailableError):
        await _posting(handler).post(_request())


@pytest.mark.parametrize(
    ("answer", "detail"),
    [
        (httpx.Response(422, json={"title": "Unprocessable", "detail": "Vendor blocked"}), "Vendor blocked"),
        (httpx.Response(422, json=["x"]), "rejected"),
        (httpx.Response(422, text="no"), "no"),
    ],
)
async def test_a_rejected_posting_is_not_retried(
    answer: httpx.Response, detail: str, caplog: pytest.LogCaptureFixture
) -> None:  # TS-04, BR-09
    with pytest.raises(PostingRejectedError, match=detail):
        await _posting(lambda _: answer).post(_request())
    assert "posting_rejected" in caplog.messages


def test_factories_select_the_adapters() -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        erp_adapter="mulesoft-mcp",
        erp_posting_adapter="mulesoft-api",
        mulesoft_mcp_url="http://mule/mcp",
        mulesoft_api_url="http://mule/api",
        mulesoft_token="secret",  # type: ignore[arg-type]  # noqa: S106
    )
    assert isinstance(factory.erp_data_adapter(settings), MuleSoftMcpErpAdapter)
    assert factory.erp_data_adapter(settings) is factory.erp_data_adapter(settings)
    assert isinstance(factory.erp_posting_adapter(settings), MuleSoftPostingAdapter)
    mock = Settings(_env_file=None, erp_posting_adapter="mock")  # type: ignore[call-arg]
    assert isinstance(factory.erp_posting_adapter(mock), MockErpPostingAdapter)


@pytest.mark.parametrize(
    ("values", "missing"),
    [
        ({"erp_adapter": "mulesoft-mcp", "mulesoft_token": "secret"}, "MULESOFT_MCP_URL"),
        ({"erp_adapter": "mulesoft-mcp", "mulesoft_mcp_url": "http://mule/mcp"}, "MULESOFT_TOKEN"),
        ({"erp_posting_adapter": "mulesoft-api", "mulesoft_token": "secret"}, "MULESOFT_API_URL"),
    ],
)
def test_missing_mulesoft_settings_stop_the_start_up(values: dict[str, Any], missing: str) -> None:  # §3.8
    settings = Settings(_env_file=None, **values)  # type: ignore[call-arg]
    with pytest.raises(ValueError, match=missing):
        if settings.erp_adapter == "mulesoft-mcp":
            factory.erp_data_adapter(settings)
        else:
            factory.erp_posting_adapter(settings)
