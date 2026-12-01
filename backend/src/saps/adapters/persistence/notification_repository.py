"""SQL implementation of the notification port (DEC-021); base of the job repositories."""

import logging
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from saps.adapters.persistence.models import Invoice, Notification, UserAccount
from saps.domain.approval_routes import RouteSnapshot, named_approvers
from saps.domain.invoices import NotificationType
from saps.domain.users import Role

log = logging.getLogger("saps.notifications")


class SqlNotifications:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def active_user_ids(self, tenant_id: UUID, role: Role) -> list[UUID]:
        rows = await self._session.execute(
            select(UserAccount.id)
            .where(UserAccount.tenant_id == tenant_id, UserAccount.role == role, UserAccount.is_active)
            .order_by(UserAccount.username)
        )
        return list(rows.scalars())

    async def approval_recipients(self, tenant_id: UUID, invoice_id: UUID, level: int) -> list[UUID]:
        route = await self._session.scalar(
            select(Invoice.approval_route).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id)
        )
        named = named_approvers(RouteSnapshot.from_json(route) if route else None, level)
        managers = await self.active_user_ids(tenant_id, Role.ACCOUNTING_MANAGER)
        if named is None:  # the default route: any Accounting Manager (DEC-079)
            return managers
        active = list(
            (
                await self._session.execute(
                    select(UserAccount.id)
                    .where(
                        UserAccount.tenant_id == tenant_id, UserAccount.id.in_(named), UserAccount.is_active
                    )
                    .order_by(UserAccount.username)
                )
            ).scalars()
        )
        if not active:  # BR-09, EC-08: nobody named can sign in; the Accounting Managers decide as a fallback
            log.warning("approval_level_no_approver", extra={"invoice_id": str(invoice_id), "level": level})
            return managers
        return active

    async def add_notifications(
        self,
        tenant_id: UUID,
        invoice_id: UUID,
        recipients: Sequence[UUID],
        notification_type: NotificationType,
        message: str,
    ) -> None:
        self._session.add_all(
            Notification(
                tenant_id=tenant_id,
                recipient_id=recipient,
                invoice_id=invoice_id,
                type=notification_type,
                message=message,
            )
            for recipient in recipients
        )
        await self._session.flush()
