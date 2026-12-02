"""Persistence port of exception handling (SAPS-20): one unit of work per operation, invoice row locked."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from saps.domain.approval_routes import RouteSnapshot
from saps.domain.exception_handling import InvoiceChange, InvoiceData
from saps.domain.invoices import ApprovalDecision, ApprovalReason, ExceptionCode, InvoiceStatus, InvoiceType
from saps.ports.matching import OpenException
from saps.ports.notifications import NotificationPort


@dataclass(frozen=True)
class InvoiceForHandling:
    id: UUID
    tenant_id: UUID
    status: InvoiceStatus
    assigned_to: UUID | None
    updated_at: datetime
    invoice_number: str | None
    vendor_name: str | None
    file_name: str
    total_amount: Decimal | None
    approval_threshold_applied: Decimal | None
    data: InvoiceData
    open_exceptions: tuple[OpenException, ...]
    invoice_type: InvoiceType | None = None
    company_code: str = ""
    time_zone: str = "UTC"
    approval_snapshot: RouteSnapshot | None = None
    """The route the invoice follows; None = default route (DEC-079)."""
    approval_level: int | None = None
    """The level waiting for a decision; None when the invoice does not wait (SAPS-55)."""
    decided_levels: Mapping[UUID, int] = field(default_factory=dict)
    """Each user who decided a level of the invoice, with that level (BR-07)."""

    @property
    def open_codes(self) -> list[ExceptionCode]:
        return [e.code for e in self.open_exceptions]


class ExceptionRepository(NotificationPort, Protocol):
    async def lock_invoice(self, tenant_id: UUID, invoice_id: UUID) -> InvoiceForHandling | None:
        """The invoice of this tenant with lines and open exceptions; its row stays locked until the end."""
        ...

    async def current_approval_threshold(self, tenant_id: UUID) -> Decimal: ...

    async def claim(self, invoice: InvoiceForHandling, user_id: UUID, *, actor: str, now: datetime) -> None:
        """Set `assigned_to` and record `CLAIM` (SAPS-20 BR-11)."""
        ...

    async def release(self, invoice: InvoiceForHandling, *, actor: str, now: datetime) -> None:
        """Clear `assigned_to` and record `RELEASE`."""
        ...

    async def save_update(
        self,
        invoice: InvoiceForHandling,
        change: InvoiceChange,
        *,
        status: InvoiceStatus,
        user_id: UUID,
        actor: str,
        now: datetime,
    ) -> None:
        """Header fields and lines (lines matched by number), the new status (Matching keeps the claim) and
        `UPDATE_FIELDS` with old and new values."""
        ...

    async def resolve(self, invoice: InvoiceForHandling, *, user_id: UUID, actor: str, now: datetime) -> None:
        """Accept the open exceptions as the user, each with the fingerprint of its values (SAPS-49 BR-05);
        the invoice goes to Matching and keeps its claim; record `RESOLVE`."""
        ...

    async def confirm_review(
        self,
        invoice: InvoiceForHandling,
        *,
        status: InvoiceStatus,
        reasons: Sequence[ApprovalReason],
        threshold: Decimal,
        user_id: UUID,
        actor: str,
        now: datetime,
    ) -> None:
        """SAPS-50: accept the open exceptions; Pending approval or Posting at once, with the reasons."""
        ...

    async def reject(self, invoice: InvoiceForHandling, reason: str, *, actor: str, now: datetime) -> None:
        """Status Rejected with the reason, clear the claim, record `REJECT`."""
        ...


class ApprovalRepository(NotificationPort, Protocol):
    """SAPS-22: the decision of an Accounting Manager on an invoice in PendingApproval."""

    async def lock_invoice(self, tenant_id: UUID, invoice_id: UUID) -> InvoiceForHandling | None: ...

    async def record_decision(
        self,
        invoice: InvoiceForHandling,
        decision: ApprovalDecision,
        comment: str | None,
        *,
        status: InvoiceStatus,
        level: int,
        level_count: int,
        next_level: int | None,
        as_fallback: bool,
        user_id: UUID,
        actor: str,
        now: datetime,
    ) -> None:
        """Approval row with its level, the new status or the next level (`rejected_reason` = comment if
        rejected), event APPROVE / REJECT."""
        ...


ApprovalUnitOfWork = Callable[[], AbstractAsyncContextManager[ApprovalRepository]]


ExceptionUnitOfWork = Callable[[], AbstractAsyncContextManager[ExceptionRepository]]
"""Starts a transaction and gives its repository; commits when the block ends, rolls back on an error."""
