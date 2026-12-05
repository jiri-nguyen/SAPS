# Mock MuleSoft (SAPS-48, ADR-0014): MCP Tools at /mcp and the posting API under /api, port 8081.
# Built by docker compose with the backend as an extra context: it runs on the backend's Python environment and
# reads the Dummy ERP fixtures, so its answers equal the Dummy ERP Adapter (BR-10).
FROM ghcr.io/astral-sh/uv:0.9.18 AS uv

FROM python:3.14-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY --from=backend pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY --from=backend src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.14-slim
RUN useradd --create-home --uid 10001 mule
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=backend fixtures ./fixtures
COPY mock_mulesoft ./mock_mulesoft
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 FIXTURES_DIR=/app/fixtures PORT=8081
USER mule
EXPOSE 8081
CMD ["python", "-m", "mock_mulesoft"]
