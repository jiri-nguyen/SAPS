"""SAPS-48 TS-12: the Local ERP Agent with a fake LLM and fake MCP tools."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from erp_agent import AgentError, ask, main, ollama_chat, ollama_tools, run
from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool

SCHEMA = {"type": "object", "properties": {"companyCode": {"type": "string"}}}


class FakeTools:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.fail = fail

    async def list_tools(self) -> ListToolsResult:
        return ListToolsResult(
            tools=[
                Tool(
                    name="get_accounting_values",
                    description="Values",
                    input_schema=SCHEMA,
                    output_schema=SCHEMA,
                )
            ]
        )

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> CallToolResult:
        self.calls.append((name, arguments or {}))
        if name == "unknown":
            raise ValueError("no such tool")
        if self.fail:
            return CallToolResult(content=[TextContent(type="text", text="bad company")], is_error=True)
        return CallToolResult(
            content=[], structured_content={"glAccounts": [{"code": "6100", "name": "Office"}]}
        )


def _tool_call(name: str, arguments: Any) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"function": {"name": name, "arguments": arguments}}],
    }


def test_mcp_tools_become_ollama_tools() -> None:
    import asyncio

    assert ollama_tools(asyncio.run(FakeTools().list_tools())) == [
        {
            "type": "function",
            "function": {"name": "get_accounting_values", "description": "Values", "parameters": SCHEMA},
        }
    ]


async def test_one_tool_call_then_the_answer() -> None:
    seen: list[list[dict[str, Any]]] = []
    replies = [
        _tool_call("get_accounting_values", {"companyCode": "vn"}),
        {"role": "assistant", "content": " 6100 "},
    ]

    async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        seen.append(list(messages))
        return replies.pop(0)

    tools = FakeTools()
    answer = await ask("Which GL accounts?", "vn", chat, tools)
    assert answer.text == "6100" and answer.rounds == 2
    assert answer.tool_calls == tools.calls == [("get_accounting_values", {"companyCode": "vn"})]
    assert '"vn"' in seen[0][0]["content"] and seen[0][1] == {"role": "user", "content": "Which GL accounts?"}
    result = seen[1][-1]
    assert result["role"] == "tool" and json.loads(result["content"])["glAccounts"][0]["code"] == "6100"


async def test_the_loop_stops_after_five_rounds_and_tool_errors_go_back() -> None:
    rounds = 0

    async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        nonlocal rounds
        rounds += 1
        return _tool_call("unknown" if rounds == 1 else "get_accounting_values", '{"companyCode": "vn"}')

    answer = await ask("loop", "vn", chat, FakeTools(fail=True))
    assert rounds == 5 and answer.rounds == 5 and "No answer after 5 rounds" in answer.text
    assert answer.tool_calls[1] == ("get_accounting_values", {"companyCode": "vn"})  # JSON string arguments


async def test_tool_errors_are_given_to_the_llm() -> None:
    messages_seen: list[dict[str, Any]] = []
    replies = [_tool_call("unknown", {}), _tool_call("get_accounting_values", {}), {"content": "sorry"}]

    async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        messages_seen[:] = messages
        return replies.pop(0)

    await ask("q", "vn", chat, FakeTools(fail=True))
    errors = [json.loads(m["content"])["error"] for m in messages_seen if m["role"] == "tool"]
    assert errors == ["ValueError: no such tool", "bad company"]


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (httpx.ConnectError("refused"), "ollama serve"),
        (httpx.Response(404, json={"error": "model not found"}), "ollama pull qwen2.5:7b"),
        (httpx.Response(500, text="boom"), "Ollama answered 500"),
    ],
)
async def test_ollama_problems_name_the_fix(answer: Any, message: str) -> None:  # EC-10
    def handler(_: httpx.Request) -> httpx.Response:
        if isinstance(answer, Exception):
            raise answer
        return answer  # type: ignore[no-any-return]

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(AgentError, match=message):
            await ollama_chat("http://ollama", "qwen2.5:7b", http)([], [])


async def test_ollama_chat_sends_the_model_and_tools() -> None:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "hi"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        reply = await ollama_chat("http://ollama/", "m", http)([{"role": "user", "content": "q"}], [])
    assert reply["content"] == "hi"
    assert sent == [
        {"model": "m", "messages": [{"role": "user", "content": "q"}], "tools": [], "stream": False}
    ]


async def test_an_unreachable_mock_is_reported() -> None:
    @asynccontextmanager
    async def down() -> AsyncIterator[FakeTools]:
        raise OSError("refused")
        yield FakeTools()

    async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        return {"content": "x"}

    with pytest.raises(AgentError, match="Mock MuleSoft cannot be reached"):
        await run("q", "vn", chat, down)


def test_main_prints_the_error_and_exits_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ERP_AGENT_MCP_URL", "http://127.0.0.1:9/mcp")  # nothing listens on port 9
    assert main(["--company", "vn", "Which GL accounts?"]) == 1
    assert "error:" in capsys.readouterr().err


def test_main_prints_the_tool_calls_and_the_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import erp_agent

    async def fake_run(question: str, company: str, chat: Any, connect: Any) -> erp_agent.Answer:
        return erp_agent.Answer("6100 Office", [("get_accounting_values", {"companyCode": company})], 2)

    monkeypatch.setattr(erp_agent, "run", fake_run)
    assert main(["--company", "vn", "q"]) == 0
    assert capsys.readouterr().out == 'tool: get_accounting_values {"companyCode": "vn"}\n6100 Office\n'


async def test_an_ollama_problem_inside_the_mcp_task_group_keeps_its_message() -> None:  # EC-10
    @asynccontextmanager
    async def connect() -> AsyncIterator[FakeTools]:
        try:
            yield FakeTools()
        except AgentError as exc:
            raise ExceptionGroup("task group", [ExceptionGroup("inner", [exc])]) from None

    async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        raise AgentError("Start it with: ollama serve")

    with pytest.raises(AgentError, match="ollama serve"):
        await run("q", "vn", chat, connect)
