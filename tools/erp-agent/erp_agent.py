"""Local ERP Agent (SAPS-48 BR-11, DEC-081): ask about the ERP data of one company with an LLM in Ollama.

A developer tool, never deployed and not part of CI. It connects only to the MCP Tools of the Mock MuleSoft,
which are read-only, so it cannot change ERP data (EC-09). The ERP data goes only to the local Ollama.

Run from the repository root, with the compose stack up and Ollama running (`ollama serve`,
`ollama pull qwen2.5:7b`):

    uv run --project backend python tools/erp-agent/erp_agent.py --company vn "Which goods receipts exist?"

Settings: OLLAMA_HOST, OLLAMA_MODEL, ERP_AGENT_MCP_URL, MULESOFT_TOKEN (see .env.example).
"""

import argparse
import asyncio
import json
import os
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, ListToolsResult

MAX_ROUNDS = 5
DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_MODEL = "qwen2.5:7b"
DEFAULT_MCP_URL = "http://localhost:8081/mcp"
SYSTEM_PROMPT = """You answer questions about the ERP data of company `{company}` for accounts payable.
Use the tools to read purchase orders, goods receipts, purchasing info records and accounting values;
always pass companyCode "{company}". You can only read: if asked to post, create or change anything, say
that you cannot.
Answer briefly and name the document numbers you used. If the tools return nothing, say so."""


class AgentError(Exception):
    """A problem the developer can fix; the message says how (EC-10)."""


class ToolClient(Protocol):
    async def list_tools(self) -> ListToolsResult: ...

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> CallToolResult: ...


Chat = Callable[[list[dict[str, Any]], list[dict[str, Any]]], Awaitable[dict[str, Any]]]


@dataclass
class Answer:
    text: str
    tool_calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    rounds: int = 0


def ollama_tools(listing: ListToolsResult) -> list[dict[str, Any]]:
    """The MCP tools as Ollama tool definitions (TS-12)."""
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or tool.name,
                "parameters": tool.input_schema,
            },
        }
        for tool in listing.tools
    ]


async def ask(
    question: str, company: str, chat: Chat, client: ToolClient, max_rounds: int = MAX_ROUNDS
) -> Answer:
    """Let the LLM call tools until it answers, at most `max_rounds` LLM calls."""
    tools = ollama_tools(await client.list_tools())
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT.format(company=company)},
        {"role": "user", "content": question},
    ]
    answer = Answer("")
    for _ in range(max_rounds):
        answer.rounds += 1
        message = await chat(messages, tools)
        messages.append(message)
        calls = message.get("tool_calls") or []
        if not calls:
            answer.text = str(message.get("content", "")).strip()
            return answer
        for call in calls:
            name = call["function"]["name"]
            arguments = call["function"].get("arguments") or {}
            if isinstance(arguments, str):
                arguments = json.loads(arguments)
            answer.tool_calls.append((name, arguments))
            messages.append(
                {"role": "tool", "tool_name": name, "content": await _tool_result(client, name, arguments)}
            )
    answer.text = f"No answer after {max_rounds} rounds. Ask a narrower question."
    return answer


async def _tool_result(client: ToolClient, name: str, arguments: dict[str, Any]) -> str:
    try:
        result = await client.call_tool(name, arguments)
    except Exception as exc:  # an unknown tool or bad arguments: the LLM reads the error and may try again
        return json.dumps({"error": f"{type(exc).__name__}: {exc}"})
    if result.is_error:
        texts = [getattr(block, "text", "") for block in result.content]
        return json.dumps({"error": " ".join(t for t in texts if t) or "tool error"})
    return json.dumps(result.structured_content)


def ollama_chat(host: str, model: str, http: httpx.AsyncClient) -> Chat:
    """One non-streamed call of the Ollama chat API; the errors name the fix (EC-10)."""

    async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        try:
            response = await http.post(
                f"{host.rstrip('/')}/api/chat",
                json={"model": model, "messages": messages, "tools": tools, "stream": False},
            )
        except httpx.ConnectError as exc:
            raise AgentError(f"Ollama is not running at {host}. Start it with: ollama serve") from exc
        if response.status_code == 404:
            raise AgentError(f"The model {model} is not pulled. Run: ollama pull {model}")
        if response.status_code != 200:
            raise AgentError(f"Ollama answered {response.status_code}: {response.text[:200]}")
        message: dict[str, Any] = response.json()["message"]
        return message

    return chat


@asynccontextmanager
async def mcp_client(url: str, token: str) -> AsyncIterator[ToolClient]:
    async with (
        httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30) as http,
        Client(streamable_http_client(url, http_client=http)) as client,
    ):
        yield client


async def run(
    question: str,
    company: str,
    chat: Chat,
    connect: Callable[[], AbstractAsyncContextManager[ToolClient]],
) -> Answer:
    try:
        async with connect() as client:
            return await ask(question, company, chat, client)
    except AgentError:
        raise
    except Exception as exc:
        found = _agent_error(exc)  # raised inside the task group of the MCP client
        if found is not None:
            raise found from exc
        raise AgentError(
            f"The Mock MuleSoft cannot be reached: {type(exc).__name__}. Start it: docker compose up -d"
        ) from exc


def _agent_error(exc: BaseException) -> AgentError | None:
    if isinstance(exc, AgentError):
        return exc
    if isinstance(exc, BaseExceptionGroup):
        for inner in exc.exceptions:
            found = _agent_error(inner)
            if found is not None:
                return found
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ask the ERP data of one company through the Mock MuleSoft.")
    parser.add_argument("--company", required=True, help="company code, for example vn, sg or my")
    parser.add_argument("question")
    args = parser.parse_args(argv)
    host = os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
    model = os.environ.get("OLLAMA_MODEL", DEFAULT_MODEL)
    url = os.environ.get("ERP_AGENT_MCP_URL", DEFAULT_MCP_URL)
    token = os.environ.get("MULESOFT_TOKEN", "mulesoft-local")

    async def go() -> Answer:
        async with httpx.AsyncClient(timeout=300) as http:
            return await run(
                args.question, args.company, ollama_chat(host, model, http), lambda: mcp_client(url, token)
            )

    try:
        answer = asyncio.run(go())
    except AgentError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for name, arguments in answer.tool_calls:
        print(f"tool: {name} {json.dumps(arguments)}")
    print(answer.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
