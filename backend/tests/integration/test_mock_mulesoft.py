"""Integration: both MuleSoft adapters against the Mock MuleSoft served over HTTP in the test process.

SAPS-48 TS-05 (every tool, unknown PO, company without data, idempotent posting, wrong token) and TS-06
(the mock answers equal the Dummy ERP Adapter for every demo company). No Docker needed.
"""

import asyncio
import json
import socket
import threading
import time
import uuid
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import uvicorn
import yaml
from mock_mulesoft.app import create_app, document_number, tool_contract
from starlette.types import Receive, Scope, Send

from saps.adapters.erp.dummy_erp import DummyErpAdapter
from saps.adapters.erp.mulesoft_mcp import MuleSoftMcpErpAdapter
from saps.adapters.erp.mulesoft_posting import MuleSoftPostingAdapter
from saps.ports.erp import ErpUnavailableError
from saps.ports.erp_posting import PostingLine, PostingRequest

BACKEND = Path(__file__).parents[2]
FIXTURES = BACKEND / "fixtures"
CONTRACT = BACKEND.parent / "docs" / "02-architecture" / "api" / "mock-mulesoft.mcp-tools.yaml"
TOKEN = "test-token"  # noqa: S105  (test-only)
DUMMY = DummyErpAdapter(FIXTURES)


class _MethodLog:
    """Records the MCP method of each request, to count `tools/list` (BR-03)."""

    def __init__(self, app: object) -> None:
        self.app = app
        self.methods: list[str] = []

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] != "/mcp":
            await self.app(scope, receive, send)  # type: ignore[operator]
            return
        messages = []
        body = b""
        while True:
            message = await receive()
            messages.append(message)
            body += message.get("body", b"")
            if not message.get("more_body"):
                break
        try:
            self.methods.append(json.loads(body).get("method", ""))
        except ValueError:
            self.methods.append("")
        pending = iter(messages)

        async def replay() -> dict[str, object]:
            return next(pending, None) or await receive()  # type: ignore[return-value]

        await self.app(scope, replay, send)  # type: ignore[operator]


@pytest.fixture(scope="module")
def mock_mulesoft() -> Iterator[tuple[str, _MethodLog]]:
    app = _MethodLog(create_app(FIXTURES, TOKEN))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning", lifespan="on"))  # type: ignore[arg-type]
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "the Mock MuleSoft did not start"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}", app
    server.should_exit = True
    thread.join(5)


def _mcp(base: str, token: str = TOKEN) -> MuleSoftMcpErpAdapter:
    return MuleSoftMcpErpAdapter(f"{base}/mcp", token, 10, 300)


async def test_every_tool_answers_like_the_dummy_erp(mock_mulesoft: tuple[str, _MethodLog]) -> None:  # TS-06
    base, log = mock_mulesoft
    adapter = _mcp(base)
    log.methods.clear()
    for company in DUMMY.company_codes:
        catalogue = DUMMY.catalogue(company)
        po_numbers = catalogue.po_numbers
        assert po_numbers, company
        assert await adapter.get_purchase_orders(company, po_numbers) == await DUMMY.get_purchase_orders(
            company, po_numbers
        )
        assert await adapter.get_goods_receipt_lines(
            company, po_numbers
        ) == await DUMMY.get_goods_receipt_lines(company, po_numbers)
        keys = catalogue.pir_keys
        assert await adapter.get_purchasing_info_records(
            company, keys
        ) == await DUMMY.get_purchasing_info_records(company, keys)
        assert await adapter.get_accounting_values(company) == await DUMMY.get_accounting_values(company)
    assert log.methods.count("tools/list") == 1  # BR-03: read once, then cached
    assert "tools/call" in log.methods


async def test_unknown_po_and_company_without_data(
    mock_mulesoft: tuple[str, _MethodLog],
) -> None:  # EC-01, EC-08
    adapter = _mcp(mock_mulesoft[0])
    assert await adapter.get_purchase_orders("vn", ["1999999"]) == {}
    assert await adapter.get_purchase_orders("zz", ["1000001"]) == {}
    assert await adapter.get_goods_receipt_lines("zz", ["1000001"]) == []
    assert await adapter.get_purchasing_info_records("zz", [("V1", "M1")]) == []
    values = await adapter.get_accounting_values("zz")
    assert values.gl_accounts == () and values.cost_centers == ()
    assert await adapter.get_purchase_orders("vn", []) == {}  # no call without PO numbers


async def test_a_wrong_token_is_not_reachable(
    mock_mulesoft: tuple[str, _MethodLog], caplog: pytest.LogCaptureFixture
) -> None:  # EC-04
    caplog.set_level("INFO")
    with pytest.raises(ErpUnavailableError):
        await _mcp(mock_mulesoft[0], "wrong").get_accounting_values("vn")
    assert "erp_auth_failed" in caplog.messages


async def test_the_mock_down_is_not_reachable() -> None:  # EC-02
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with pytest.raises(ErpUnavailableError):
        await MuleSoftMcpErpAdapter(f"http://127.0.0.1:{port}/mcp", TOKEN, 2, 0).get_accounting_values("vn")


def _request(invoice_id: uuid.UUID) -> PostingRequest:
    return PostingRequest(
        invoice_id,
        "vn",
        "V100",
        "INV-1",
        date(2027, 3, 1),
        "USD",
        Decimal("100.00"),
        Decimal("10.00"),
        Decimal("110.00"),
        [PostingLine(1, "1000001", 1, "DO-1", Decimal(2), Decimal("50.00"), Decimal("100.00"), None, None)],
    )


async def test_posting_twice_gives_the_same_document(
    mock_mulesoft: tuple[str, _MethodLog], caplog: pytest.LogCaptureFixture
) -> None:  # BR-08, EC-06
    caplog.set_level("INFO")
    adapter = MuleSoftPostingAdapter(f"{mock_mulesoft[0]}/api", TOKEN, 10)
    invoice_id = uuid.uuid4()
    first = await adapter.post(_request(invoice_id))
    second = await adapter.post(_request(invoice_id))
    assert first == second and first.document_number == document_number(str(invoice_id))
    assert first.document_number.startswith("MULE-")
    assert caplog.messages.count("posting_sent") == 2 and caplog.messages.count("posting_retried") == 1
    with pytest.raises(ErpUnavailableError):
        await MuleSoftPostingAdapter(f"{mock_mulesoft[0]}/api", "wrong", 10).post(_request(invoice_id))


async def test_health_is_open(mock_mulesoft: tuple[str, _MethodLog]) -> None:
    import httpx

    async with httpx.AsyncClient() as client:
        assert (await client.get(f"{mock_mulesoft[0]}/health")).json() == {"status": "ok"}
        assert (await client.get(f"{mock_mulesoft[0]}/api/v1/supplier-invoices")).status_code == 401


def test_the_documented_tool_contract_is_the_served_one() -> None:  # the doc cannot drift
    documented = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    assert documented == asyncio.run(tool_contract(FIXTURES))


def test_the_mock_needs_a_token() -> None:
    with pytest.raises(ValueError, match="MULESOFT_TOKEN"):
        create_app(FIXTURES, "")


def test_the_command_dumps_the_contract_or_serves(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from mock_mulesoft import __main__ as command

    monkeypatch.setenv("FIXTURES_DIR", str(FIXTURES))
    monkeypatch.setattr("sys.argv", ["mock_mulesoft", "--dump-tools"])
    command.main()
    assert capsys.readouterr().out == CONTRACT.read_text(encoding="utf-8")
    served: list[int] = []
    monkeypatch.setattr(command.uvicorn, "run", lambda app, host, port, log_level: served.append(port))
    monkeypatch.setenv("MULESOFT_TOKEN", TOKEN)
    monkeypatch.setenv("PORT", "18081")
    monkeypatch.setattr("sys.argv", ["mock_mulesoft"])
    command.main()
    assert served == [18081]
