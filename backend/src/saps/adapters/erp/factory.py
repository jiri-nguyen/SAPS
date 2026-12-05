"""Selection of the ERP adapters for the SAPS Worker and the SAPS API (ADR-0001, ADR-0013, ADR-0014)."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from saps.adapters.erp.dummy_erp import DummyErpAdapter
from saps.adapters.erp.mock_posting import MockErpPostingAdapter
from saps.adapters.erp.mulesoft_mcp import MuleSoftMcpErpAdapter
from saps.adapters.erp.mulesoft_posting import MuleSoftPostingAdapter
from saps.config import Settings
from saps.ports.erp import ErpDataPort
from saps.ports.erp_posting import ErpPostingPort


@dataclass(frozen=True)
class MuleSoftConnection:
    """One MuleSoft endpoint with its credential (SAPS-48 §3.8); hashable, so the adapters are built once."""

    url: str
    token: str
    timeout_seconds: float


def mulesoft_connection(settings: Settings, url: str | None, url_key: str) -> MuleSoftConnection:
    """The connection of a MuleSoft adapter; a missing URL or token stops the start-up (SAPS-48 §3.8)."""
    token = settings.mulesoft_token.get_secret_value() if settings.mulesoft_token else ""
    if not url:
        raise ValueError(f"{url_key} is required by the MuleSoft adapters")
    if not token:
        raise ValueError("MULESOFT_TOKEN is required by the MuleSoft adapters")
    return MuleSoftConnection(url, token, settings.mulesoft_timeout_seconds)


def erp_data_adapter(settings: Settings) -> ErpDataPort:
    """The ERP Data Port selected by ERP_ADAPTER: `dummy` or `mulesoft-mcp`."""
    if settings.erp_adapter == "mulesoft-mcp":
        connection = mulesoft_connection(settings, settings.mulesoft_mcp_url, "MULESOFT_MCP_URL")
        return _mcp_adapter(connection, settings.accounting_values_cache_seconds)
    return erp_adapter(settings.erp_adapter, settings.fixtures_dir)


def erp_posting_adapter(settings: Settings) -> ErpPostingPort:
    """The ERP Posting Port selected by ERP_POSTING_ADAPTER: `mock` or `mulesoft-api`."""
    if settings.erp_posting_adapter == "mulesoft-api":
        connection = mulesoft_connection(settings, settings.mulesoft_api_url, "MULESOFT_API_URL")
        return _posting_adapter(connection)
    if settings.erp_posting_adapter != "mock":
        raise ValueError(f"Unknown ERP_POSTING_ADAPTER: {settings.erp_posting_adapter}")
    return MockErpPostingAdapter()


@lru_cache
def erp_adapter(name: str, fixtures_dir: Path) -> ErpDataPort:
    """The Dummy ERP Adapter (ADR-0001); the fixtures are parsed once."""
    if name != "dummy":
        raise ValueError(f"Unknown ERP_ADAPTER: {name}")
    return DummyErpAdapter(fixtures_dir)


@lru_cache
def _mcp_adapter(connection: MuleSoftConnection, cache_seconds: int) -> ErpDataPort:
    """One adapter per connection: its tool list and accounting values caches are shared."""
    return MuleSoftMcpErpAdapter(connection.url, connection.token, connection.timeout_seconds, cache_seconds)


@lru_cache
def _posting_adapter(connection: MuleSoftConnection) -> ErpPostingPort:
    return MuleSoftPostingAdapter(connection.url, connection.token, connection.timeout_seconds)
