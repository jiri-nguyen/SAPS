"""Approval routes (SAPS-55): the Accounting Manager reads and saves the routes of the company.

Check order for a save: route type (404, EC-05) → lock the route → problems (422, EC-04) → replace → count
the waiting invoices, which keep their snapshot (DEC-079). The last save wins; only the last change is kept.
"""

import logging
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from saps.application.exception_handling import UnprocessableError
from saps.domain.approval_routes import CompanyUserInfo, route_problems
from saps.domain.invoices import InvoiceType
from saps.domain.users import CurrentUser
from saps.ports.approval_routes import ApprovalRouteRepository, SavedRoute
from saps.ports.matching_settings import MatchingSettingsRepository

log = logging.getLogger("saps.approval_routes")


class InvalidRouteError(UnprocessableError):
    """The route to save is not valid; `fields` maps the API field name to the message."""

    def __init__(self, fields: dict[str, str]) -> None:
        super().__init__("The approval route is not valid.")
        self.fields = fields


@dataclass(frozen=True)
class RoutesView:
    approval_threshold: Decimal
    routes: dict[InvoiceType, SavedRoute]


@dataclass(frozen=True)
class SavedRouteResult:
    route: SavedRoute
    waiting_invoices: int


class ApprovalRouteService:
    def __init__(self, routes: ApprovalRouteRepository, settings: MatchingSettingsRepository) -> None:
        self._routes = routes
        self._settings = settings

    async def get(self, user: CurrentUser) -> RoutesView:
        threshold = (await self._settings.get(user.tenant_id)).rules.approval_threshold
        return RoutesView(threshold, await self._routes.routes(user.tenant_id))

    async def users(self, user: CurrentUser) -> list[CompanyUserInfo]:
        return [u for u in await self._routes.company_users(user.tenant_id) if u.active]

    async def update(
        self, user: CurrentUser, invoice_type: InvoiceType, levels: list[list[UUID]]
    ) -> SavedRouteResult:
        await self._routes.lock_route(user.tenant_id, invoice_type)
        users = {u.user_id: u for u in await self._routes.company_users(user.tenant_id)}
        problems = route_problems(levels, users)
        if problems:
            raise InvalidRouteError(problems)
        await self._routes.replace_route(user.tenant_id, invoice_type, levels, user.username)
        saved = (await self._routes.routes(user.tenant_id))[invoice_type]
        waiting = await self._routes.waiting_invoices(user.tenant_id, invoice_type)
        log.info(
            "approval_route_updated",
            extra={
                "tenant_id": str(user.tenant_id),
                "user_id": str(user.user_id),
                "invoice_type": invoice_type.value,
                "level_count": len(levels),
                "waiting_invoices": waiting,
            },
        )
        return SavedRouteResult(saved, waiting)
