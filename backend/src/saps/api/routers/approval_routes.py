"""Approval route operations: getApprovalRoutes, updateApprovalRoute, listCompanyUsers (SAPS-55)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from saps.api.deps import approval_route_service, require_roles
from saps.api.problems import FieldProblem
from saps.api.schemas import (
    ApprovalRoute,
    ApprovalRoutes,
    ApprovalRouteSaved,
    ApprovalRouteUpdate,
    CompanyUser,
)
from saps.application.approval_routes import ApprovalRouteService, InvalidRouteError
from saps.domain.approval_routes import ROUTE_TYPES, UnknownRouteTypeError, route_type
from saps.domain.users import CurrentUser, Role

router = APIRouter(tags=["ApprovalRoutes"])

Manager = Annotated[CurrentUser, Depends(require_roles(Role.ACCOUNTING_MANAGER))]
Service = Annotated[ApprovalRouteService, Depends(approval_route_service)]


@router.get("/v1/approval-routes", operation_id="getApprovalRoutes", response_model_by_alias=True)
async def get_approval_routes(user: Manager, service: Service) -> ApprovalRoutes:
    view = await service.get(user)
    return ApprovalRoutes(
        approval_threshold_usd=view.approval_threshold,
        routes=[
            ApprovalRoute.of(invoice_type, view.routes.get(invoice_type)) for invoice_type in ROUTE_TYPES
        ],
    )


@router.put(
    "/v1/approval-routes/{invoice_type}", operation_id="updateApprovalRoute", response_model_by_alias=True
)
async def update_approval_route(
    invoice_type: str, body: ApprovalRouteUpdate, user: Manager, service: Service
) -> ApprovalRouteSaved:
    try:
        kind = route_type(invoice_type)  # EC-05: trade PO invoices are not approved
    except UnknownRouteTypeError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "There is no approval route for this invoice type."
        ) from exc
    try:
        result = await service.update(user, kind, [level.approver_ids for level in body.levels])
    except InvalidRouteError as exc:
        errors = [{"field": field, "message": message} for field, message in exc.fields.items()]
        raise FieldProblem(status.HTTP_422_UNPROCESSABLE_CONTENT, exc.detail, errors) from exc
    return ApprovalRouteSaved(
        route=ApprovalRoute.of(kind, result.route), waiting_invoices=result.waiting_invoices
    )


@router.get("/v1/users", operation_id="listCompanyUsers", response_model_by_alias=True)
async def list_company_users(user: Manager, service: Service) -> list[CompanyUser]:
    return [CompanyUser.of(u) for u in await service.users(user)]
