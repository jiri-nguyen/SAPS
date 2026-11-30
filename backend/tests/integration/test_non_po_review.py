"""Integration: SAPS-50 human review of non-PO invoices through the SAPS API (TS-02 to TS-05)."""

import uuid
from typing import Any

import pytest

from saps.adapters.persistence.db import session_factory
from saps.adapters.persistence.posting_repository import SqlPostingUnitOfWork
from saps.domain.invoices import NotificationType
from tests.integration.api_world import Api

pytestmark = pytest.mark.integration

DS08 = "ds-08/invoices/ds-08-non-po.pdf"  # 450.00 → above the threshold
DS29 = "ds-29/invoices/ds-29-non-po-below-threshold.pdf"  # 220.00, dated 2027-08-02
DS30 = "ds-30/invoices/ds-30-non-po-delayed.pdf"  # 165.00, dated 2026-01-20
DS12 = "ds-12/invoices/ds-12-price-outside-tolerance.pdf"  # a trade PO invoice (EX6)


async def _line(api: Api, invoice_id: uuid.UUID, **changes: Any) -> dict[str, Any]:
    """The first line of the invoice as an InvoiceLineUpdate, with `changes`."""
    line = (await api.get(invoice_id))["lines"][0]
    body = {
        key: line[key]
        for key in (
            "lineNumber",
            "description",
            "poNumber",
            "poLineNumber",
            "quantity",
            "unitPrice",
            "lineAmount",
        )
    }
    return {**body, **changes}


async def _reviewed(api: Api, sample: str, gl: str = "640000", cc: str = "CC-1000") -> uuid.UUID:
    invoice_id = await api.sample(sample)
    assert (await api.claim("alice", invoice_id)).status_code == 200
    line = await _line(api, invoice_id, glAccount=gl, costCenter=cc)
    response = await api.update("alice", invoice_id, {"lines": [line]})
    assert response.status_code == 200, response.text  # not a matching field: no re-match (BR-02)
    return invoice_id


async def test_the_accounting_values_of_the_company(api: Api) -> None:  # TS-05
    for who in ("alice", "manager"):
        body = (await api.request(who, "GET", "/v1/accounting-values")).json()
        assert {"code": "640000", "name": "Consulting services"} in body["glAccounts"]
        assert {"code": "CC-1000", "name": "Finance"} in body["costCenters"]


async def test_the_assignment_is_saved_without_re_matching(api: Api) -> None:  # BR-02
    invoice_id = await _reviewed(api, DS08)
    line = (await api.get(invoice_id))["lines"][0]
    assert (line["glAccount"], line["costCenter"]) == ("640000", "CC-1000")
    assert api.queue.rematch == []


async def test_invalid_values_and_po_invoices_are_refused(api: Api) -> None:  # EC-02, EC-03
    invoice_id = await api.sample(DS08)
    await api.claim("alice", invoice_id)
    bad = await api.update("alice", invoice_id, {"lines": [await _line(api, invoice_id, glAccount="999999")]})
    assert bad.status_code == 422
    assert {e["field"] for e in bad.json()["errors"]} == {"lines[0].glAccount"}
    po = await api.sample(DS12)
    await api.claim("alice", po)
    refused = await api.update("alice", po, {"lines": [await _line(api, po, glAccount="640000")]})
    assert refused.status_code == 422 and "non-PO" in refused.json()["detail"]


async def test_an_incomplete_review_is_refused_with_every_missing_item(api: Api) -> None:  # BR-03, EC-01
    invoice_id = await api.sample(DS08)
    await api.claim("alice", invoice_id)
    response = await api.resolve("alice", invoice_id)
    assert response.status_code == 422
    assert {e["field"] for e in response.json()["errors"]} == {"lines[0].glAccount", "lines[0].costCenter"}
    assert (await api.get(invoice_id))["status"] == "EXCEPTION"


async def test_above_the_threshold_goes_to_the_manager_at_once(api: Api) -> None:  # BR-04, BR-05
    invoice_id = await _reviewed(api, DS08)
    response = await api.resolve("alice", invoice_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["approvalReasons"], body["assignedTo"]) == (
        "PENDING_APPROVAL",
        ["ABOVE_THRESHOLD"],
        None,
    )
    assert api.queue.rematch == [] and api.queue.posting == []  # no re-run (DEC-076)
    assert (await api.notifications(invoice_id))["Manager"] == [NotificationType.APPROVAL_REQUESTED]
    last = (await api.request("alice", "GET", f"/v1/invoices/{invoice_id}/events")).json()["items"][-1]
    assert (last["action"], last["statusTo"]) == ("RESOLVE", "PENDING_APPROVAL")
    assert last["details"] == {"codes": ["EX2"], "review": True, "reasons": ["ABOVE_THRESHOLD"]}

    approved = await api.decide("manager", invoice_id, "APPROVED")  # BR-07
    assert approved.json()["status"] == "POSTING" and api.queue.posting == [invoice_id]
    async with SqlPostingUnitOfWork(session_factory(api.engine))() as repo:
        to_post = await repo.lock_invoice(invoice_id)
    assert to_post is not None
    assert [(line.gl_account, line.cost_center) for line in to_post.request.lines] == [("640000", "CC-1000")]


async def test_below_the_threshold_is_posted(api: Api) -> None:  # BR-05
    invoice_id = await _reviewed(api, DS29, gl="641000", cc="CC-2000")
    response = await api.resolve("alice", invoice_id)
    assert response.status_code == 200
    assert (response.json()["status"], response.json()["approvalReasons"]) == ("POSTING", None)
    assert api.queue.posting == [invoice_id] and api.queue.rematch == []


async def test_a_delayed_invoice_goes_to_the_manager(api: Api) -> None:  # BR-05, DEC-075
    invoice_id = await _reviewed(api, DS30)
    body = (await api.resolve("alice", invoice_id)).json()
    assert (body["status"], body["approvalReasons"]) == ("PENDING_APPROVAL", ["DELAYED_INVOICE"])
    assert [e["code"] for e in body["exceptions"]] == ["EX2"]  # no EX15 for a non-PO invoice


async def test_a_duplicate_is_accepted_with_the_review(api: Api) -> None:  # EC-06
    await api.sample(DS29)
    second = await _reviewed(api, DS29)
    codes = sorted(e["code"] for e in (await api.get(second))["exceptions"] if e["status"] == "OPEN")
    assert codes == ["EX2", "EX9"]
    body = (await api.resolve("alice", second)).json()
    assert body["status"] == "POSTING" and all(e["status"] == "RESOLVED" for e in body["exceptions"])
