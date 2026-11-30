"""Selection of the ERP Data Port adapter, shared by the SAPS Worker and the SAPS API (ADR-0001, SAPS-50)."""

from functools import lru_cache
from pathlib import Path

from saps.adapters.erp.dummy_erp import DummyErpAdapter
from saps.ports.erp import ErpDataPort


@lru_cache
def erp_adapter(name: str, fixtures_dir: Path) -> ErpDataPort:
    """Selected by ERP_ADAPTER; only `dummy` exists until MuleSoft (SAPS-48)."""
    if name != "dummy":
        raise ValueError(f"Unknown ERP_ADAPTER: {name}")
    return DummyErpAdapter(fixtures_dir)
