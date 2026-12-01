"""Persistence port of the approval routes use case (SAPS-55): routes per company and the company's users."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from saps.domain.approval_routes import CompanyUserInfo
from saps.domain.invoices import InvoiceType


@dataclass(frozen=True)
class SavedRoute:
    invoice_type: InvoiceType
    levels: tuple[tuple[CompanyUserInfo, ...], ...]
    updated_at: datetime
    updated_by: str
    """Display name of the user who saved the route."""


class ApprovalRouteRepository(Protocol):
    async def routes(self, tenant_id: UUID) -> dict[InvoiceType, SavedRoute]:
        """The saved routes of the company; a type without a route is missing (default route, DEC-079)."""
        ...

    async def company_users(self, tenant_id: UUID) -> list[CompanyUserInfo]:
        """Every user of the company, active or not, sorted by display name."""
        ...

    async def lock_route(self, tenant_id: UUID, invoice_type: InvoiceType) -> None:
        """Serialize concurrent saves of one route until the transaction ends."""
        ...

    async def replace_route(
        self, tenant_id: UUID, invoice_type: InvoiceType, levels: Sequence[Sequence[UUID]], actor: str
    ) -> None: ...

    async def waiting_invoices(self, tenant_id: UUID, invoice_type: InvoiceType) -> int:
        """Invoices of the type in Pending approval (they keep their snapshot, DEC-079)."""
        ...
