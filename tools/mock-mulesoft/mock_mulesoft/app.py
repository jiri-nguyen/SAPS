"""Mock MuleSoft (SAPS-48, ADR-0014, DEC-082): invented MuleSoft MCP Tools and posting API, for development
and CI.

- `/mcp`: four read tools over MCP Streamable HTTP, from the Dummy ERP fixtures of each demo company (BR-10);
- `/api/v1/supplier-invoices`: the posting API; the document number is `MULE-` and a hash of the
  idempotency key;
- `/health`: open; everything else needs `Authorization: Bearer <MULESOFT_TOKEN>`.

The contracts are docs/02-architecture/api/mock-mulesoft.mcp-tools.yaml and mock-mulesoft.openapi.yaml.
There is no write tool: the Local ERP Agent can only read (DEC-081).
"""

import hashlib
import hmac
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Header, Response
from mcp.server.caching import CacheHint
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, ConfigDict, Field
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.types import ASGIApp, Receive, Scope, Send

from saps.adapters.erp.dummy_erp import DummyErpAdapter

DECIMAL = r"^-?\d+(\.\d+)?$"
DAY = r"^\d{4}-\d{2}-\d{2}$"
TOOL_LIST_TTL_MS = 3_600_000
ALLOWED_HOSTS = ["localhost:*", "127.0.0.1:*", "mock-mulesoft:*"]

Decimal = Annotated[str, Field(pattern=DECIMAL, description="Decimal as a string")]
Day = Annotated[str, Field(pattern=DAY, description="Date YYYY-MM-DD")]
CompanyCode = Annotated[str, Field(min_length=1, max_length=20, description="Company code of the ERP")]
PoNumbers = Annotated[list[str], Field(min_length=1, max_length=50, description="PO numbers, 1 to 50")]


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PurchaseOrderLine(_Out):
    lineNumber: int  # camelCase: the invented MuleSoft contract
    description: str
    orderedQuantity: Decimal
    unitPrice: Decimal
    materialNumber: str | None


class PurchaseOrder(_Out):
    poNumber: str
    vendorCode: str
    currency: str
    status: Literal["OPEN", "CLOSED"]
    poDate: Day | None
    lines: list[PurchaseOrderLine]


class PurchaseOrders(_Out):
    purchaseOrders: list[PurchaseOrder]


class GoodsReceiptLine(_Out):
    grNumber: str
    poNumber: str
    poLineNumber: int
    receivedQuantity: Decimal
    doNumber: str


class GoodsReceiptLines(_Out):
    goodsReceiptLines: list[GoodsReceiptLine]


class PirKey(_Out):
    vendorCode: str = Field(min_length=1, max_length=20)
    materialNumber: str = Field(min_length=1, max_length=40)


class PurchasingInfoRecord(_Out):
    vendorCode: str
    materialNumber: str
    unitPrice: Decimal
    validFrom: Day
    validTo: Day | None


class PurchasingInfoRecords(_Out):
    purchasingInfoRecords: list[PurchasingInfoRecord]


class AccountingValue(_Out):
    code: str
    name: str


class AccountingValues(_Out):
    glAccounts: list[AccountingValue]
    costCenters: list[AccountingValue]


def mcp_server(erp: DummyErpAdapter) -> MCPServer:
    """The four read tools; each declares its output schema (DEC-080)."""
    server = MCPServer(
        "Mock MuleSoft",
        instructions="Read-only ERP data of one company per call. Decimals are strings, dates YYYY-MM-DD.",
        cache_hints={"tools/list": CacheHint(ttl_ms=TOOL_LIST_TTL_MS)},
    )

    @server.tool(description="Purchase orders with their lines. Unknown PO numbers are left out.")
    async def get_purchase_orders(companyCode: CompanyCode, poNumbers: PoNumbers) -> PurchaseOrders:
        orders = await erp.get_purchase_orders(companyCode, poNumbers)
        return PurchaseOrders(
            purchaseOrders=[
                PurchaseOrder(
                    poNumber=order.po_number,
                    vendorCode=order.vendor_code,
                    currency=order.currency,
                    status="OPEN" if order.is_open else "CLOSED",
                    poDate=order.po_date.isoformat() if order.po_date else None,
                    lines=[
                        PurchaseOrderLine(
                            lineNumber=line.po_line_number,
                            description=line.description,
                            orderedQuantity=str(line.ordered_quantity),
                            unitPrice=str(line.unit_price),
                            materialNumber=line.material_number,
                        )
                        for line in order.lines.values()
                    ],
                )
                for order in orders.values()
            ]
        )

    @server.tool(
        description="Goods receipt lines of the purchase orders, with the delivery order (DO) number."
    )
    async def get_goods_receipt_lines(
        companyCode: CompanyCode,
        poNumbers: PoNumbers,
    ) -> GoodsReceiptLines:
        lines = await erp.get_goods_receipt_lines(companyCode, poNumbers)
        return GoodsReceiptLines(
            goodsReceiptLines=[
                GoodsReceiptLine(
                    grNumber=line.gr_number,
                    poNumber=line.po_number,
                    poLineNumber=line.po_line_number,
                    receivedQuantity=str(line.received_quantity),
                    doNumber=line.do_number,
                )
                for line in lines
            ]
        )

    @server.tool(
        description="Purchasing info records (agreed prices) of vendor and material pairs, all periods."
    )
    async def get_purchasing_info_records(
        companyCode: CompanyCode,
        items: Annotated[list[PirKey], Field(min_length=1, max_length=100)],
    ) -> PurchasingInfoRecords:
        records = await erp.get_purchasing_info_records(
            companyCode, [(item.vendorCode, item.materialNumber) for item in items]
        )
        return PurchasingInfoRecords(
            purchasingInfoRecords=[
                PurchasingInfoRecord(
                    vendorCode=pir.vendor_code,
                    materialNumber=pir.material_number,
                    unitPrice=str(pir.unit_price),
                    validFrom=pir.valid_from.isoformat(),
                    validTo=pir.valid_to.isoformat() if pir.valid_to else None,
                )
                for pir in records
            ]
        )

    @server.tool(description="The valid GL accounts and cost centers of the company.")
    async def get_accounting_values(companyCode: CompanyCode) -> AccountingValues:
        values = await erp.get_accounting_values(companyCode)
        return AccountingValues(
            glAccounts=[AccountingValue(code=v.code, name=v.name) for v in values.gl_accounts],
            costCenters=[AccountingValue(code=v.code, name=v.name) for v in values.cost_centers],
        )

    return server


class SupplierInvoiceLine(BaseModel):
    lineNumber: int
    poNumber: str | None = None
    poLineNumber: int | None = None
    doNumber: str | None = None
    quantity: Decimal | None = None
    unitPrice: Decimal | None = None
    lineAmount: Decimal | None = None
    glAccount: str | None = None
    costCenter: str | None = None


class SupplierInvoice(BaseModel):
    companyCode: CompanyCode
    vendorCode: str | None = None
    invoiceNumber: str | None = None
    invoiceDate: Day | None = None
    currency: str
    subtotalAmount: Decimal | None = None
    taxAmount: Decimal | None = None
    totalAmount: Decimal | None = None
    lines: list[SupplierInvoiceLine]


class PostingAnswer(BaseModel):
    documentNumber: str


def document_number(idempotency_key: str) -> str:
    """The same key always gives the same number, also after a restart (BR-08, BR-10)."""
    return "MULE-" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:10].upper()


def posting_api() -> FastAPI:
    api = FastAPI(title="Mock MuleSoft posting API", docs_url=None, redoc_url=None, openapi_url=None)
    seen: set[str] = set()

    @api.post("/v1/supplier-invoices", operation_id="postSupplierInvoice", status_code=201)
    async def post_supplier_invoice(
        invoice: SupplierInvoice,
        response: Response,
        idempotency_key: Annotated[str, Header(min_length=1, max_length=100)],
    ) -> PostingAnswer:
        if idempotency_key in seen:
            response.status_code = 200
        seen.add(idempotency_key)
        return PostingAnswer(documentNumber=document_number(idempotency_key))

    return api


class BearerAuth:
    """`Authorization: Bearer <token>` on everything but `/health` (spec §3.7)."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        self._app = app
        self._expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] != "/health":
            given = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(given, self._expected):
                problem = {"type": "about:blank", "title": "Unauthorized", "status": 401}
                await JSONResponse(problem, status_code=401, media_type="application/problem+json")(
                    scope, receive, send
                )
                return
        await self._app(scope, receive, send)


async def _health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def create_app(fixtures_dir: Path, token: str) -> Starlette:
    """The whole Mock MuleSoft: the MCP app is the root, so `/mcp` answers without a redirect."""
    if not token:
        raise ValueError("MULESOFT_TOKEN is required")
    server = mcp_server(DummyErpAdapter(fixtures_dir))
    app = server.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(allowed_hosts=ALLOWED_HOSTS),
    )
    app.router.routes.extend([Route("/health", _health), Mount("/api", posting_api())])
    app.add_middleware(BearerAuth, token=token)
    return app


async def tool_contract(fixtures_dir: Path) -> dict[str, Any]:
    """The tools with their schemas, as docs/02-architecture/api/mock-mulesoft.mcp-tools.yaml holds them."""
    server = mcp_server(DummyErpAdapter(fixtures_dir))
    tools = await server.list_tools()
    return {
        "tools": [
            {
                "name": tool.name,
                "description": tool.description,
                "inputSchema": tool.input_schema,
                "outputSchema": tool.output_schema,
            }
            for tool in tools
        ]
    }
