"""MuleSoft Posting Adapter (ADR-0014, SAPS-48): the ERP Posting Port through the MuleSoft API.

One `POST /v1/supplier-invoices` per invoice with `Idempotency-Key: <invoice ID>` (BR-08): the same key gives
the same ERP document. `422` is a rejection (BR-09); a timeout, a transport error, `401` or `5xx` may be
retried.
"""

import logging
from decimal import Decimal
from typing import Any

import httpx

from saps.ports.erp import ErpUnavailableError
from saps.ports.erp_posting import PostingRejectedError, PostingRequest, PostingResult

log = logging.getLogger("saps.worker.posting")

SUPPLIER_INVOICES_PATH = "/v1/supplier-invoices"


class MuleSoftPostingAdapter:
    def __init__(
        self,
        base_url: str,
        token: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._url = base_url.rstrip("/") + SUPPLIER_INVOICES_PATH
        self._token = token
        self._timeout = timeout_seconds
        self._transport = transport  # tests pass an httpx.MockTransport

    async def post(self, request: PostingRequest) -> PostingResult:
        context = {"invoice_id": str(request.invoice_id), "company_code": request.company_code}
        headers = {"Authorization": f"Bearer {self._token}", "Idempotency-Key": str(request.invoice_id)}
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.post(self._url, json=posting_body(request), headers=headers)
        except httpx.HTTPError as exc:
            log.warning("erp_unavailable", extra={**context, "error": type(exc).__name__})
            raise ErpUnavailableError(f"MuleSoft posting failed: {type(exc).__name__}") from exc
        if response.status_code == 422:
            detail = _detail(response)
            log.error("posting_rejected", extra={**context, "detail": detail})
            raise PostingRejectedError(detail)
        if response.status_code == 401:
            log.error("erp_auth_failed", extra=context)
            raise ErpUnavailableError("MuleSoft refused the token")
        if response.status_code not in (200, 201):
            log.warning("erp_unavailable", extra={**context, "status": response.status_code})
            raise ErpUnavailableError(f"MuleSoft posting answered {response.status_code}")
        try:
            number = str(response.json()["documentNumber"])
        except (ValueError, KeyError, TypeError) as exc:
            log.warning("erp_unavailable", extra={**context, "error": "invalid answer"})
            raise ErpUnavailableError("MuleSoft posting answer has no document number") from exc
        if response.status_code == 200:  # the same key again: a retry after a lost answer (EC-06)
            log.info("posting_retried", extra={**context, "document_number": number})
        log.info("posting_sent", extra={**context, "document_number": number})
        return PostingResult(number)


def posting_body(request: PostingRequest) -> dict[str, Any]:
    """The JSON body of `postSupplierInvoice` (mock-mulesoft.openapi.yaml): decimals as strings."""
    return {
        "companyCode": request.company_code,
        "vendorCode": request.vendor_code,
        "invoiceNumber": request.invoice_number,
        "invoiceDate": request.invoice_date.isoformat() if request.invoice_date else None,
        "currency": request.currency,
        "subtotalAmount": _amount(request.subtotal_amount),
        "taxAmount": _amount(request.tax_amount),
        "totalAmount": _amount(request.total_amount),
        "lines": [
            {
                "lineNumber": line.line_number,
                "poNumber": line.po_number,
                "poLineNumber": line.po_line_number,
                "doNumber": line.do_number,
                "quantity": _amount(line.quantity),
                "unitPrice": _amount(line.unit_price),
                "lineAmount": _amount(line.line_amount),
                "glAccount": line.gl_account,
                "costCenter": line.cost_center,
            }
            for line in request.lines
        ],
    }


def _amount(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:200]
    if not isinstance(body, dict):
        return "rejected"
    return str(body.get("detail") or body.get("title") or "rejected")
