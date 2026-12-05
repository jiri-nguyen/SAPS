# Mock MuleSoft

Invented MuleSoft MCP Tools and posting API for development and CI (SAPS-48, ADR-0014, DEC-082).
See the Developer Guide, section "Mock MuleSoft and the Local ERP Agent".

- Contracts: `docs/02-architecture/api/mock-mulesoft.mcp-tools.yaml` (generated with `--dump-tools`) and
  `docs/02-architecture/api/mock-mulesoft.openapi.yaml`.
- Run outside docker, from `backend/`:
  `MULESOFT_TOKEN=mulesoft-local PYTHONPATH=../tools/mock-mulesoft uv run python -m mock_mulesoft`
- Regenerate the tool contract after a change of the tools:
  `PYTHONPATH=../tools/mock-mulesoft uv run python -m mock_mulesoft --dump-tools > ../docs/02-architecture/api/mock-mulesoft.mcp-tools.yaml`
