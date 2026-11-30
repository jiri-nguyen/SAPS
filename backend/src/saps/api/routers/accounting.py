"""getAccountingValues: the company's GL accounts and cost centers for non-PO invoices (SAPS-50, DEC-074)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select

from saps.adapters.persistence.models import Tenant
from saps.api.deps import TenantDb, User, erp_data
from saps.api.schemas import AccountingValues
from saps.ports.erp import ErpDataPort

router = APIRouter(prefix="/v1/accounting-values", tags=["Invoices"])


@router.get("", operation_id="getAccountingValues", response_model_by_alias=True)
async def get_accounting_values(
    user: User, session: TenantDb, erp: Annotated[ErpDataPort, Depends(erp_data)]
) -> AccountingValues:
    """Both roles; the company of the signed-in user (SAPS-50 BR-02)."""
    code = await session.scalar(select(Tenant.code).where(Tenant.id == user.tenant_id))
    return AccountingValues.of(await erp.get_accounting_values(code or ""))
