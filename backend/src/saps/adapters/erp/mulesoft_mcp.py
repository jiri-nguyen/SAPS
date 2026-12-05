"""MuleSoft MCP ERP Adapter (ADR-0014, SAPS-48): the ERP Data Port through MuleSoft MCP Tools.

A plain MCP client, no LLM (BR-02): each port method calls one fixed tool. Each call opens a short connection
to the MCP endpoint (BR-03); the tool list with the output schemas is cached as long as the server allows, or
one hour.
Every result must declare and match an output schema (BR-04); any failure raises `ErpUnavailableError`.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from contextvars import ContextVar
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

import httpx2
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from mcp import Client
from mcp.client.caching import CacheConfig, InMemoryResponseCacheStore
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, ListToolsResult

from saps.domain.matching import GoodsReceiptLine, PurchaseOrder, PurchaseOrderLine, PurchasingInfoRecord
from saps.domain.non_po_review import AccountingValue, AccountingValues
from saps.ports.erp import ErpUnavailableError

log = logging.getLogger("saps.erp")

GET_PURCHASE_ORDERS = "get_purchase_orders"
GET_GOODS_RECEIPT_LINES = "get_goods_receipt_lines"
GET_PURCHASING_INFO_RECORDS = "get_purchasing_info_records"
GET_ACCOUNTING_VALUES = "get_accounting_values"

MAX_PO_NUMBERS = 50
"""Per tool call (mock-mulesoft.mcp-tools.yaml); more PO numbers are sent in further calls."""
MAX_PIR_ITEMS = 100
TOOL_LIST_TTL_MS = 3_600_000
"""How long the tool list is reused when the server gives no cache hint."""


_HTTP_STATUSES: ContextVar[list[int] | None] = ContextVar("mulesoft_http_statuses", default=None)
"""The HTTP status codes of the current tool call: the MCP SDK reports a 401 only as a generic error."""


class McpClient(Protocol):
    """The part of `mcp.Client` the adapter uses; unit tests pass a fake."""

    async def list_tools(self) -> ListToolsResult: ...

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> CallToolResult: ...


OpenClient = Callable[[], AbstractAsyncContextManager[McpClient]]


class _InvalidResultError(Exception):
    """The tool is missing, declares no output schema, or its result does not match (EC-03)."""


class MuleSoftMcpErpAdapter:
    def __init__(
        self,
        url: str,
        token: str,
        timeout_seconds: float,
        accounting_cache_seconds: float,
        open_client: OpenClient | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._url = url
        self._token = token
        self._timeout = timeout_seconds
        self._accounting_ttl = accounting_cache_seconds
        self._open_client = open_client or self._connect
        self._clock = clock
        self._tool_cache = CacheConfig(
            store=InMemoryResponseCacheStore(),
            partition="saps",
            target_id=url,
            default_ttl_ms=TOOL_LIST_TTL_MS,
        )
        self._validators: dict[tuple[str, int], Draft202012Validator] = {}
        self._accounting: dict[str, tuple[float, AccountingValues]] = {}

    async def get_purchase_orders(
        self, company_code: str, po_numbers: Sequence[str]
    ) -> dict[str, PurchaseOrder]:
        orders: dict[str, PurchaseOrder] = {}
        for chunk in _chunks(_unique(po_numbers), MAX_PO_NUMBERS):
            content = await self._call(
                GET_PURCHASE_ORDERS, company_code, {"companyCode": company_code, "poNumbers": chunk}
            )
            for item in content["purchaseOrders"]:
                order = _purchase_order(item)
                orders[order.po_number] = order
        return orders

    async def get_goods_receipt_lines(
        self, company_code: str, po_numbers: Sequence[str]
    ) -> list[GoodsReceiptLine]:
        lines: list[GoodsReceiptLine] = []
        for chunk in _chunks(_unique(po_numbers), MAX_PO_NUMBERS):
            content = await self._call(
                GET_GOODS_RECEIPT_LINES, company_code, {"companyCode": company_code, "poNumbers": chunk}
            )
            lines.extend(_goods_receipt_line(item) for item in content["goodsReceiptLines"])
        return lines

    async def get_purchasing_info_records(
        self, company_code: str, keys: Sequence[tuple[str, str]]
    ) -> list[PurchasingInfoRecord]:
        records: list[PurchasingInfoRecord] = []
        for chunk in _chunks(_unique(keys), MAX_PIR_ITEMS):
            items = [{"vendorCode": vendor, "materialNumber": material} for vendor, material in chunk]
            content = await self._call(
                GET_PURCHASING_INFO_RECORDS, company_code, {"companyCode": company_code, "items": items}
            )
            records.extend(_purchasing_info_record(item) for item in content["purchasingInfoRecords"])
        return records

    async def get_accounting_values(self, company_code: str) -> AccountingValues:
        """Cached per company for ACCOUNTING_VALUES_CACHE_SECONDS (BR-07)."""
        cached = self._accounting.get(company_code)
        if cached is not None and cached[0] > self._clock():
            return cached[1]
        content = await self._call(GET_ACCOUNTING_VALUES, company_code, {"companyCode": company_code})
        values = AccountingValues(
            tuple(sorted((_accounting_value(v) for v in content["glAccounts"]), key=lambda v: v.code)),
            tuple(sorted((_accounting_value(v) for v in content["costCenters"]), key=lambda v: v.code)),
        )
        self._accounting[company_code] = (self._clock() + self._accounting_ttl, values)
        return values

    async def _call(self, tool: str, company_code: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """One tool call in its own connection; the checked `structuredContent`."""
        started = time.perf_counter()
        context = {"tool": tool, "company_code": company_code}
        statuses: list[int] = []
        reset = _HTTP_STATUSES.set(statuses)
        try:
            async with asyncio.timeout(self._timeout), self._open_client() as client:
                listing = await client.list_tools()  # served from the cache after the first call
                validator = self._validator(listing, tool)
                result = await client.call_tool(tool, arguments)
            content = self._checked(result, validator)
        except _InvalidResultError as exc:
            log.error("erp_tool_invalid", extra={**context, "reason": str(exc)})
            raise ErpUnavailableError(f"MuleSoft tool {tool}: {exc}") from exc
        except Exception as exc:  # a timeout, a transport error, an MCP error
            if 401 in statuses or _is_unauthorized(exc):
                log.error("erp_auth_failed", extra=context)
            else:
                log.warning("erp_unavailable", extra={**context, "error": type(exc).__name__})
            raise ErpUnavailableError(f"MuleSoft tool {tool} failed: {type(exc).__name__}") from exc
        finally:
            _HTTP_STATUSES.reset(reset)
        log.info(
            "erp_tool_called",
            extra={
                **context,
                "duration_ms": round((time.perf_counter() - started) * 1000),
                "item_count": sum(len(v) for v in content.values() if isinstance(v, list)),
            },
        )
        return content

    def _validator(self, listing: ListToolsResult, tool: str) -> Draft202012Validator:
        found = next((t for t in listing.tools if t.name == tool), None)
        if found is None:
            raise _InvalidResultError("the tool is not listed")
        if not found.output_schema:
            raise _InvalidResultError("the tool declares no output schema")
        key = (tool, hash(repr(found.output_schema)))
        if key not in self._validators:
            try:
                Draft202012Validator.check_schema(found.output_schema)
            except SchemaError as exc:
                raise _InvalidResultError("the output schema is not valid") from exc
            self._validators[key] = Draft202012Validator(found.output_schema)
        return self._validators[key]

    @staticmethod
    def _checked(result: CallToolResult, validator: Draft202012Validator) -> dict[str, Any]:
        if result.is_error:
            raise _InvalidResultError("the tool returned an error")
        content: dict[str, Any] | None = result.structured_content
        if content is None:
            raise _InvalidResultError("the result has no structured content")
        try:
            validator.validate(content)
        except ValidationError as exc:
            raise _InvalidResultError(f"the result does not match the output schema: {exc.message}") from exc
        return content

    @asynccontextmanager
    async def _connect(self) -> AsyncIterator[McpClient]:
        headers = {"Authorization": f"Bearer {self._token}"}
        async with (
            httpx2.AsyncClient(
                headers=headers, timeout=self._timeout, event_hooks={"response": [_record_status]}
            ) as http,
            Client(
                streamable_http_client(self._url, http_client=http),
                cache=self._tool_cache,
                read_timeout_seconds=self._timeout,
            ) as client,
        ):
            yield client


async def _record_status(response: httpx2.Response) -> None:
    statuses = _HTTP_STATUSES.get()
    if statuses is not None:
        statuses.append(response.status_code)


def _is_unauthorized(exc: BaseException) -> bool:
    """An HTTP 401 error anywhere in the chain or the exception group (EC-04)."""
    seen: set[int] = set()
    pending: list[BaseException] = [exc]
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, httpx2.HTTPStatusError) and current.response.status_code == 401:
            return True
        if isinstance(current, BaseExceptionGroup):
            pending.extend(current.exceptions)
        pending.extend(e for e in (current.__cause__, current.__context__) if e is not None)
    return False


def _unique[T](items: Sequence[T]) -> list[T]:
    return list(dict.fromkeys(items))


def _chunks[T](items: list[T], size: int) -> list[list[T]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _decimal(value: str) -> Decimal:
    return Decimal(value)


def _optional_date(value: str | None) -> date | None:
    return None if value is None else date.fromisoformat(value)


def _purchase_order(item: Mapping[str, Any]) -> PurchaseOrder:
    lines = {
        int(line["lineNumber"]): PurchaseOrderLine(
            int(line["lineNumber"]),
            line["description"],
            _decimal(line["orderedQuantity"]),
            _decimal(line["unitPrice"]),
            line.get("materialNumber"),
        )
        for line in item["lines"]
    }
    return PurchaseOrder(
        item["poNumber"],
        item["vendorCode"],
        item["currency"],
        lines,
        item["status"] == "OPEN",
        _optional_date(item.get("poDate")),
    )


def _goods_receipt_line(item: Mapping[str, Any]) -> GoodsReceiptLine:
    return GoodsReceiptLine(
        item["grNumber"],
        item["poNumber"],
        int(item["poLineNumber"]),
        _decimal(item["receivedQuantity"]),
        item["doNumber"],
    )


def _purchasing_info_record(item: Mapping[str, Any]) -> PurchasingInfoRecord:
    return PurchasingInfoRecord(
        item["vendorCode"],
        item["materialNumber"],
        _decimal(item["unitPrice"]),
        date.fromisoformat(item["validFrom"]),
        _optional_date(item.get("validTo")),
    )


def _accounting_value(item: Mapping[str, Any]) -> AccountingValue:
    return AccountingValue(item["code"], item["name"])
