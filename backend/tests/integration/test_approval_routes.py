"""Integration: SAPS-55 approval routes with several levels through the API on a real PostgreSQL."""

import uuid
from typing import Any

import pytest
from sqlalchemy import select

from saps.adapters.persistence.db import session_factory
from saps.adapters.persistence.models import Notification
from saps.domain.invoices import NotificationType
from tests.integration.api_world import Api

pytestmark = pytest.mark.integration

DS26 = "ds-26/invoices/ds-26-non-trade-above-threshold.pdf"  # non-trade PO, 440.00 → Pending approval
DS16 = "ds-16/invoices/ds-16-rejected-at-approval.pdf"  # another non-trade PO invoice above the threshold
DS08 = "ds-08/invoices/ds-08-non-po.pdf"  # non-PO, 450.00 → EX2, then the review
NON_TRADE = "NON_TRADE_PO"


def _id(api: Api, who: str) -> str:
    return str(api.users[who].user_id)


async def _set_route(api: Api, *levels: list[str], invoice_type: str = NON_TRADE) -> Any:
    body = {"levels": [{"approverIds": [_id(api, who) for who in level]} for level in levels]}
    response = await api.request("manager", "PUT", f"/v1/approval-routes/{invoice_type}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


async def _three_levels(api: Api) -> None:  # the example of the Product Owner: member, member, manager
    await _set_route(api, ["alice"], ["bob"], ["manager"])


async def _waiting(api: Api, sample: str = DS26) -> uuid.UUID:
    invoice_id = await api.sample(sample)
    assert (await api.get(invoice_id))["status"] == "PENDING_APPROVAL"
    return invoice_id


# TS-01: the routes ------------------------------------------------------------------------------------


async def test_a_company_starts_without_routes_and_only_a_manager_reads_them(api: Api) -> None:  # DEC-079
    body = (await api.request("manager", "GET", "/v1/approval-routes")).json()
    assert body["approvalThresholdUsd"] == "300.00"
    assert [(r["invoiceType"], r["levels"], r["updatedBy"]) for r in body["routes"]] == [
        ("NON_TRADE_PO", None, None),
        ("NON_PO", None, None),
    ]
    assert (await api.request("alice", "GET", "/v1/approval-routes")).status_code == 403
    assert (
        await api.request("alice", "PUT", f"/v1/approval-routes/{NON_TRADE}", json={"levels": []})
    ).status_code == 403


async def test_a_saved_route_is_read_back_with_the_last_change(api: Api) -> None:  # BR-03
    saved = await _set_route(api, ["alice", "bob"], ["manager"])
    assert saved["waitingInvoices"] == 0
    route = (await api.request("manager", "GET", "/v1/approval-routes")).json()["routes"][0]
    assert [[a["displayName"] for a in lvl["approvers"]] for lvl in route["levels"]] == [
        ["Bob", "Member"],  # sorted by name
        ["Manager"],
    ]
    assert route["updatedBy"] == "Manager" and route["updatedAt"]
    await _set_route(api, ["manager2"])  # a save replaces the whole route
    again = (await api.request("manager", "GET", "/v1/approval-routes")).json()["routes"][0]
    assert [lvl["level"] for lvl in again["levels"]] == [1]


async def test_the_route_is_validated(api: Api) -> None:  # EC-04, EC-05
    ghost = str(uuid.uuid4())
    cases: list[tuple[list[Any], str]] = [
        ([], "levels"),
        ([{"approverIds": []}], "levels[0].approverIds"),
        ([{"approverIds": [ghost]}], "levels[0].approverIds"),
        (
            [{"approverIds": [_id(api, "alice")]}, {"approverIds": [_id(api, "alice")]}],
            "levels[1].approverIds",
        ),
        ([{"approverIds": [_id(api, "alice")]}] * 6, "levels"),
    ]
    for levels, field in cases:
        response = await api.request(
            "manager", "PUT", f"/v1/approval-routes/{NON_TRADE}", json={"levels": levels}
        )
        assert response.status_code == 422, (levels, response.text)
        assert field in {e["field"] for e in response.json()["errors"]}
    trade = await api.request("manager", "PUT", "/v1/approval-routes/TRADE_PO", json={"levels": []})
    assert trade.status_code == 404
    unknown = await api.request("manager", "PUT", "/v1/approval-routes/OTHER", json={"levels": []})
    assert unknown.status_code == 404
    routes = (await api.request("manager", "GET", "/v1/approval-routes")).json()["routes"]
    assert routes[0]["levels"] is None  # nothing was saved


async def test_the_company_users_are_the_approver_picker(api: Api) -> None:
    users = (await api.request("manager", "GET", "/v1/users")).json()
    assert {u["displayName"] for u in users} == {"Member", "Bob", "Manager", "Second Manager"}
    assert all(u["active"] for u in users) and {u["role"] for u in users} == {
        "ACCOUNTING_MEMBER",
        "ACCOUNTING_MANAGER",
    }
    assert (await api.request("alice", "GET", "/v1/users")).status_code == 403


# TS-02/TS-03: the snapshot -----------------------------------------------------------------------------


async def test_an_invoice_copies_the_route_when_it_enters_approval(api: Api) -> None:  # BR-04, DEC-079
    await _three_levels(api)
    invoice_id = await _waiting(api)
    body = await api.get(invoice_id, "alice")
    route = body["approvalRoute"]
    assert route["defaultRoute"] is False and route["currentLevel"] == 1
    assert [[a["displayName"] for a in lvl["approvers"]] for lvl in route["levels"]] == [
        ["Member"],
        ["Bob"],
        ["Manager"],
    ]
    assert body["canDecideApproval"] is True
    assert (await api.get(invoice_id, "bob"))["canDecideApproval"] is False  # level 2 is Bob's, not yet
    assert (await api.get(invoice_id, "manager2"))["canDecideApproval"] is True  # a manager is the fallback
    assert await api.notifications(invoice_id) == {"Member": [NotificationType.APPROVAL_REQUESTED]}  # BR-08


async def test_without_a_route_the_invoice_follows_the_default_route(api: Api) -> None:  # EC-10
    invoice_id = await _waiting(api)
    body = await api.get(invoice_id, "manager")
    assert body["approvalRoute"]["defaultRoute"] is True and body["approvalRoute"]["currentLevel"] == 1
    assert (
        body["canDecideApproval"] is True
        and (await api.get(invoice_id, "alice"))["canDecideApproval"] is False
    )
    assert set(await api.notifications(invoice_id)) == {"Manager", "Second Manager"}


async def test_a_change_of_the_route_does_not_change_waiting_invoices(api: Api) -> None:  # BR-05, EC-06
    await _three_levels(api)
    invoice_id = await _waiting(api)
    saved = await _set_route(api, ["manager2"])
    assert saved["waitingInvoices"] == 1
    route = (await api.get(invoice_id))["approvalRoute"]
    assert len(route["levels"]) == 3  # it keeps the route it entered with
    later = await _waiting(api, DS16)
    assert len((await api.get(later))["approvalRoute"]["levels"]) == 1


# TS-04: the levels ------------------------------------------------------------------------------------


async def test_three_levels_end_in_posting_with_a_history(api: Api) -> None:  # BR-06, BR-10, DS-31
    await _three_levels(api)
    invoice_id = await _waiting(api)
    first = (await api.decide("alice", invoice_id, "APPROVED", "OK 1", 1)).json()
    assert (first["status"], first["approvalRoute"]["currentLevel"]) == ("PENDING_APPROVAL", 2)
    assert (await api.notifications(invoice_id))["Bob"] == [NotificationType.APPROVAL_REQUESTED]
    assert (await api.decide("bob", invoice_id, "APPROVED", None, 2)).json()["approvalRoute"][
        "currentLevel"
    ] == 3
    assert api.queue.posting == []
    last = (await api.decide("manager", invoice_id, "APPROVED", "Final", 3)).json()
    assert last["status"] == "POSTING" and api.queue.posting == [invoice_id]
    levels = last["approvalRoute"]["levels"]
    assert [
        (lvl["decision"]["decidedBy"]["displayName"], lvl["decision"]["asFallback"]) for lvl in levels
    ] == [
        ("Member", False),
        ("Bob", False),
        ("Manager", False),
    ]
    assert last["approvalRoute"]["currentLevel"] is None and last["canDecideApproval"] is False
    notified = await api.notifications(invoice_id)
    assert set(notified) == {"Member", "Bob", "Manager"}  # each approver was asked once, at their level


async def test_a_rejection_at_a_middle_level_is_final(api: Api) -> None:  # DEC-014
    await _three_levels(api)
    invoice_id = await _waiting(api)
    await api.decide("alice", invoice_id, "APPROVED", None, 1)
    body = (await api.decide("bob", invoice_id, "REJECTED", "Wrong vendor.", 2)).json()
    assert (body["status"], body["rejectedReason"]) == ("REJECTED", "Wrong vendor.")
    assert api.queue.posting == []
    assert (await api.decide("manager", invoice_id, "APPROVED", None, 3)).status_code == 409


async def test_who_may_decide(api: Api) -> None:  # BR-06, BR-07, EC-01 to EC-03
    await _three_levels(api)
    invoice_id = await _waiting(api)
    assert (
        await api.decide("bob", invoice_id, "APPROVED", None, 1)
    ).status_code == 403  # not named at level 1
    assert (
        await api.decide("alice", invoice_id, "APPROVED", None, 2)
    ).status_code == 409  # level 2 is not current
    fallback = (await api.decide("manager2", invoice_id, "APPROVED", None, 1)).json()  # a manager not named
    assert fallback["approvalRoute"]["levels"][0]["decision"]["asFallback"] is True
    assert (
        await api.decide("manager2", invoice_id, "APPROVED", None, 2)
    ).status_code == 403  # a second level
    assert (
        await api.decide("alice", invoice_id, "APPROVED", None, 2)
    ).status_code == 403  # not named at level 2
    assert (await api.decide("bob", invoice_id, "APPROVED", None, 2)).status_code == 200


async def test_a_level_without_an_active_approver_asks_the_managers(api: Api) -> None:  # BR-09, EC-08
    from saps.adapters.persistence.models import UserAccount

    await _three_levels(api)
    async with session_factory(api.engine)() as session, session.begin():
        alice = await session.get(UserAccount, api.users["alice"].user_id)
        assert alice is not None
        alice.is_active = False
    invoice_id = await _waiting(api)
    assert set(await api.notifications(invoice_id)) == {"Manager", "Second Manager"}


# TS-05: the Approval queue ---------------------------------------------------------------------------


async def _queue(api: Api, who: str) -> list[str]:
    response = await api.request(who, "GET", "/v1/invoices?status=PENDING_APPROVAL&approver=me")
    assert response.status_code == 200, response.text
    return [item["id"] for item in response.json()["items"]]


async def test_the_approval_queue_shows_the_invoices_at_the_level_of_the_caller(api: Api) -> None:  # BR-08
    await _three_levels(api)
    invoice_id = await _waiting(api)
    assert await _queue(api, "alice") == [str(invoice_id)]
    assert await _queue(api, "bob") == []  # level 2 is Bob's, not yet
    assert await _queue(api, "manager") == []  # named at level 3 only; not on the default route
    await api.decide("alice", invoice_id, "APPROVED", None, 1)
    assert await _queue(api, "alice") == [] and await _queue(api, "bob") == [str(invoice_id)]


async def test_on_the_default_route_every_manager_sees_the_invoice(api: Api) -> None:
    invoice_id = await _waiting(api)
    assert await _queue(api, "manager") == [await _first(invoice_id)] == await _queue(api, "manager2")
    assert await _queue(api, "alice") == []


async def _first(invoice_id: uuid.UUID) -> str:
    return str(invoice_id)


# TS-03: the non-PO review enters the route ----------------------------------------------------------


async def test_the_confirmation_of_a_non_po_review_takes_the_snapshot_of_the_non_po_route(api: Api) -> None:
    await _set_route(api, ["alice"], ["manager"], invoice_type="NON_PO")
    invoice_id = await api.sample(DS08)
    await api.claim("alice", invoice_id)
    line = (await api.get(invoice_id))["lines"][0]
    keep = ("lineNumber", "description", "poNumber", "poLineNumber", "quantity", "unitPrice", "lineAmount")
    body = {"lines": [{**{k: line[k] for k in keep}, "glAccount": "640000", "costCenter": "CC-1000"}]}
    assert (await api.update("alice", invoice_id, body)).status_code == 200
    confirmed = await api.resolve("alice", invoice_id)
    assert confirmed.status_code == 200 and confirmed.json()["status"] == "PENDING_APPROVAL"
    route = confirmed.json()["approvalRoute"]
    assert route["defaultRoute"] is False and [lvl["level"] for lvl in route["levels"]] == [1, 2]
    async with session_factory(api.engine)() as session:  # only the approver of level 1 is asked (BR-08)
        asked = (
            await session.execute(
                select(Notification.recipient_id).where(
                    Notification.invoice_id == invoice_id,
                    Notification.type == NotificationType.APPROVAL_REQUESTED,
                )
            )
        ).scalars()
        assert list(asked) == [api.users["alice"].user_id]
