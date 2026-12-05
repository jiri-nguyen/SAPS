"""ERP Data Port (ADR-0001): POs, goods receipts and more; dummy fixtures or MuleSoft MCP Tools (ADR-0014)."""

from collections.abc import Sequence
from typing import Protocol

from saps.domain.matching import GoodsReceiptLine, PurchaseOrder, PurchasingInfoRecord
from saps.domain.non_po_review import AccountingValues


class ErpUnavailableError(Exception):
    """The ERP cannot be reached or gave an invalid answer (SAPS-48 BR-04): retried, or answered with 503."""


class ErpDataPort(Protocol):
    """One call of each per invoice, for all its PO numbers (SAPS-19 NFR-SCAL-001)."""

    async def get_purchase_orders(
        self, company_code: str, po_numbers: Sequence[str]
    ) -> dict[str, PurchaseOrder]:
        """Known purchase orders of the company by PO number; unknown numbers are missing (SAPS-42 BR-03)."""
        ...

    async def get_goods_receipt_lines(
        self, company_code: str, po_numbers: Sequence[str]
    ) -> list[GoodsReceiptLine]:
        """Goods receipt lines with their DO number (SAPS-51 BR-02)."""
        ...

    async def get_purchasing_info_records(
        self, company_code: str, keys: Sequence[tuple[str, str]]
    ) -> list[PurchasingInfoRecord]:
        """Purchasing info records of the (vendor, material) pairs, all validity periods (SAPS-51)."""
        ...

    async def get_accounting_values(self, company_code: str) -> AccountingValues:
        """The company's valid GL accounts and cost centers (SAPS-50, DEC-074)."""
        ...
