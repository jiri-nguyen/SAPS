"""SQL implementation of the approval route port (SAPS-55); runs in the request's transaction."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from saps.adapters.persistence.models import (
    ApprovalRoute,
    ApprovalRouteApprover,
    Invoice,
    UserAccount,
)
from saps.domain.approval_routes import CompanyUserInfo, snapshot_of
from saps.domain.invoices import InvoiceStatus, InvoiceType
from saps.ports.approval_routes import SavedRoute


def _info(user: UserAccount) -> CompanyUserInfo:
    return CompanyUserInfo(user.id, user.display_name, user.role, user.is_active)


class SqlApprovalRouteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def routes(self, tenant_id: UUID) -> dict[InvoiceType, SavedRoute]:
        session = self._session
        users = {u.id: u for u in (await session.execute(select(UserAccount))).scalars()}
        by_username = {u.username: u for u in users.values()}
        result: dict[InvoiceType, SavedRoute] = {}
        for route in (
            await session.execute(select(ApprovalRoute).where(ApprovalRoute.tenant_id == tenant_id))
        ).scalars():
            rows = (
                await session.execute(
                    select(ApprovalRouteApprover)
                    .where(
                        ApprovalRouteApprover.tenant_id == tenant_id,
                        ApprovalRouteApprover.invoice_type == route.invoice_type,
                    )
                    .order_by(ApprovalRouteApprover.level_number, ApprovalRouteApprover.created_at)
                )
            ).scalars()
            levels: dict[int, list[CompanyUserInfo]] = {}
            for row in rows:
                levels.setdefault(row.level_number, []).append(_info(users[row.user_id]))
            author = by_username.get(route.updated_by)
            result[route.invoice_type] = SavedRoute(
                route.invoice_type,
                tuple(tuple(sorted(levels[n], key=lambda u: u.display_name)) for n in sorted(levels)),
                route.updated_at,
                author.display_name if author else route.updated_by,
            )
        return result

    async def company_users(self, tenant_id: UUID) -> list[CompanyUserInfo]:
        rows = await self._session.execute(
            select(UserAccount).where(UserAccount.tenant_id == tenant_id).order_by(UserAccount.display_name)
        )
        return [_info(u) for u in rows.scalars()]

    async def lock_route(self, tenant_id: UUID, invoice_type: InvoiceType) -> None:
        await self._session.execute(
            select(ApprovalRoute)
            .where(ApprovalRoute.tenant_id == tenant_id, ApprovalRoute.invoice_type == invoice_type)
            .with_for_update()
        )

    async def replace_route(
        self, tenant_id: UUID, invoice_type: InvoiceType, levels: Sequence[Sequence[UUID]], actor: str
    ) -> None:
        session = self._session
        route = await session.get(ApprovalRoute, (tenant_id, invoice_type))
        if route is None:
            session.add(
                ApprovalRoute(
                    tenant_id=tenant_id, invoice_type=invoice_type, created_by=actor, updated_by=actor
                )
            )
        else:
            route.updated_by = actor
            await session.execute(
                delete(ApprovalRouteApprover).where(
                    ApprovalRouteApprover.tenant_id == tenant_id,
                    ApprovalRouteApprover.invoice_type == invoice_type,
                )
            )
        await session.flush()
        session.add_all(
            ApprovalRouteApprover(
                tenant_id=tenant_id,
                invoice_type=invoice_type,
                level_number=number,
                user_id=user_id,
                created_by=actor,
                updated_by=actor,
            )
            for number, approver_ids in enumerate(levels, start=1)
            for user_id in approver_ids
        )
        await session.flush()

    async def waiting_invoices(self, tenant_id: UUID, invoice_type: InvoiceType) -> int:
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(Invoice)
                .where(
                    Invoice.tenant_id == tenant_id,
                    Invoice.invoice_type == invoice_type,
                    Invoice.status == InvoiceStatus.PENDING_APPROVAL,
                )
            )
        ) or 0


async def route_snapshot_json(
    session: AsyncSession, tenant_id: UUID, invoice_type: InvoiceType | None
) -> list[dict[str, Any]] | None:
    """The snapshot an invoice copies when it enters approval (DEC-079); None = default route."""
    if invoice_type is None:
        return None
    route = (await SqlApprovalRouteRepository(session).routes(tenant_id)).get(invoice_type)
    snapshot = snapshot_of(route.levels if route else ())
    return snapshot.to_json() if snapshot else None
