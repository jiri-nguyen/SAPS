"""SAPS-55 approval route rules: validation of a route, the snapshot and who may decide a level."""

from uuid import UUID, uuid4

import pytest

from saps.domain.approval_routes import (
    CompanyUserInfo,
    RouteApprover,
    RouteLevel,
    RouteSnapshot,
    UnknownRouteTypeError,
    Verdict,
    decision_verdict,
    level_count,
    named_approvers,
    next_level,
    route_problems,
    route_type,
    snapshot_of,
)
from saps.domain.invoices import InvoiceType
from saps.domain.users import Role


def _user(name: str, role: Role = Role.ACCOUNTING_MEMBER, active: bool = True) -> CompanyUserInfo:
    return CompanyUserInfo(uuid4(), name, role, active)


M1, M2, M3 = _user("Member 1"), _user("Member 2"), _user("Member 3")
BOSS = _user("Manager 1", Role.ACCOUNTING_MANAGER)
GONE = _user("Left", active=False)
USERS = {u.user_id: u for u in (M1, M2, M3, BOSS, GONE)}


@pytest.mark.parametrize("value", ["NON_TRADE_PO", "NON_PO"])
def test_routes_exist_for_the_invoice_types_that_need_approval(value: str) -> None:  # BR-01
    assert route_type(value) is InvoiceType(value)


@pytest.mark.parametrize("value", ["TRADE_PO", "OTHER"])
def test_there_is_no_route_for_trade_po_or_an_unknown_type(value: str) -> None:  # EC-05
    with pytest.raises(UnknownRouteTypeError):
        route_type(value)


def test_the_example_of_the_product_owner_is_a_valid_route() -> None:  # MTG-20270301-15
    levels = [[M1.user_id, M2.user_id], [M3.user_id], [BOSS.user_id]]
    assert route_problems(levels, USERS) == {}


@pytest.mark.parametrize("count", [0, 6])
def test_a_route_has_one_to_five_levels(count: int) -> None:  # BR-02
    levels = [[BOSS.user_id]] * count
    assert list(route_problems(levels, USERS)) == ["levels"]


def test_five_levels_are_allowed() -> None:
    people = [_user(f"M{i}") for i in range(5)]
    users = {u.user_id: u for u in people}
    assert route_problems([[u.user_id] for u in people], users) == {}


def test_every_problem_names_its_level() -> None:  # EC-04
    problems = route_problems(
        [[], [uuid4()], [GONE.user_id], [M1.user_id], [M1.user_id, BOSS.user_id]], USERS
    )
    assert list(problems) == [
        "levels[0].approverIds",
        "levels[1].approverIds",
        "levels[2].approverIds",
        "levels[4].approverIds",
    ]
    assert "at least one approver" in problems["levels[0].approverIds"]
    assert "not in your company" in problems["levels[1].approverIds"]
    assert "can no longer sign in" in problems["levels[2].approverIds"]
    assert "more than once" in problems["levels[4].approverIds"]


def test_a_person_twice_in_one_level_is_refused() -> None:
    assert list(route_problems([[M1.user_id, M1.user_id]], USERS)) == ["levels[0].approverIds"]


def test_the_snapshot_round_trips_through_json() -> None:  # DEC-079
    snapshot = snapshot_of([[M1, M2], [BOSS]])
    assert snapshot is not None and level_count(snapshot) == 2
    assert RouteSnapshot.from_json(snapshot.to_json()) == snapshot
    assert snapshot.to_json()[0]["approvers"][0] == {"id": str(M1.user_id), "name": "Member 1"}


def test_an_empty_route_is_the_default_route() -> None:  # DEC-079
    assert snapshot_of([]) is None and level_count(None) == 1
    assert named_approvers(None, 1) is None


def test_levels_run_in_order_and_end_with_the_last() -> None:  # BR-06
    snapshot = snapshot_of([[M1], [M2], [BOSS]])
    assert [next_level(snapshot, n) for n in (1, 2, 3)] == [2, 3, None]
    assert next_level(None, 1) is None


def test_the_named_approvers_of_a_level() -> None:
    snapshot = snapshot_of([[M1, M2], [BOSS]])
    assert named_approvers(snapshot, 1) == (M1.user_id, M2.user_id)
    assert named_approvers(snapshot, 9) == ()


ROUTE = RouteSnapshot(
    (
        RouteLevel(1, (RouteApprover(M1.user_id, "Member 1"),)),
        RouteLevel(2, (RouteApprover(BOSS.user_id, "Manager 1"),)),
    )
)


def _verdict(
    snapshot: RouteSnapshot | None, level: int, user: CompanyUserInfo, decided: dict[UUID, int] | None = None
) -> Verdict:
    return decision_verdict(snapshot, level, user.user_id, user.role, decided or {})


def test_a_named_approver_decides_their_level() -> None:  # BR-06
    assert _verdict(ROUTE, 1, M1) is Verdict.NAMED and _verdict(ROUTE, 2, BOSS) is Verdict.NAMED


def test_an_unnamed_manager_is_the_fallback_and_an_unnamed_member_is_refused() -> None:  # DEC-078
    assert _verdict(ROUTE, 1, BOSS) is Verdict.FALLBACK
    assert _verdict(ROUTE, 2, M1) is Verdict.FORBIDDEN and _verdict(ROUTE, 1, M2) is Verdict.FORBIDDEN


def test_the_default_route_belongs_to_every_manager() -> None:  # DEC-079
    assert _verdict(None, 1, BOSS) is Verdict.NAMED and _verdict(None, 1, M1) is Verdict.FORBIDDEN


def test_nobody_decides_a_second_level() -> None:  # BR-07, EC-03
    assert _verdict(ROUTE, 2, BOSS, {BOSS.user_id: 1}) is Verdict.FORBIDDEN
    assert (
        _verdict(ROUTE, 1, BOSS, {BOSS.user_id: 1}) is Verdict.FALLBACK
    )  # the same level is not another level
