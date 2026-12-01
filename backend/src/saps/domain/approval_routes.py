"""Approval routes with several levels (SAPS-55, DEC-077 to DEC-079). Pure domain code, no framework imports.

A company has at most one route per approvable invoice type. An invoice copies the route when it enters
Pending approval (the snapshot); `None` stands for the default route: one level, decided by any
Accounting Manager.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from uuid import UUID

from saps.domain.invoices import InvoiceType
from saps.domain.users import Role

MAX_LEVELS = 5
ROUTE_TYPES: tuple[InvoiceType, ...] = (InvoiceType.NON_TRADE_PO, InvoiceType.NON_PO)  # BR-01, DEC-071


class UnknownRouteTypeError(Exception):
    """EC-05: trade PO invoices are not approved, so they have no route."""


def route_type(value: str) -> InvoiceType:
    try:
        invoice_type = InvoiceType(value)
    except ValueError:
        raise UnknownRouteTypeError(value) from None
    if invoice_type not in ROUTE_TYPES:
        raise UnknownRouteTypeError(value)
    return invoice_type


@dataclass(frozen=True)
class CompanyUserInfo:
    user_id: UUID
    display_name: str
    role: Role
    active: bool


@dataclass(frozen=True)
class RouteApprover:
    user_id: UUID
    name: str


@dataclass(frozen=True)
class RouteLevel:
    number: int
    approvers: tuple[RouteApprover, ...]


@dataclass(frozen=True)
class RouteSnapshot:
    """The route an invoice follows (DEC-079); stored as JSON on the invoice."""

    levels: tuple[RouteLevel, ...]

    def to_json(self) -> list[dict[str, Any]]:
        return [
            {
                "level": lvl.number,
                "approvers": [{"id": str(a.user_id), "name": a.name} for a in lvl.approvers],
            }
            for lvl in self.levels
        ]

    @classmethod
    def from_json(cls, data: Sequence[Mapping[str, Any]]) -> RouteSnapshot:
        return cls(
            tuple(
                RouteLevel(
                    int(item["level"]),
                    tuple(RouteApprover(UUID(str(a["id"])), str(a["name"])) for a in item["approvers"]),
                )
                for item in data
            )
        )


def snapshot_of(levels: Sequence[Sequence[CompanyUserInfo]]) -> RouteSnapshot | None:
    """The snapshot of a saved route; an empty route is the default route."""
    if not levels:
        return None
    return RouteSnapshot(
        tuple(
            RouteLevel(number, tuple(RouteApprover(u.user_id, u.display_name) for u in users))
            for number, users in enumerate(levels, start=1)
        )
    )


def level_count(snapshot: RouteSnapshot | None) -> int:
    return 1 if snapshot is None else len(snapshot.levels)


def named_approvers(snapshot: RouteSnapshot | None, level: int) -> tuple[UUID, ...] | None:
    """The named approvers of a level; None on the default route (any Accounting Manager)."""
    if snapshot is None:
        return None
    for lvl in snapshot.levels:
        if lvl.number == level:
            return tuple(a.user_id for a in lvl.approvers)
    return ()


def next_level(snapshot: RouteSnapshot | None, level: int) -> int | None:
    """The level after an approval at `level`; None after the last level (→ Posting, BR-06)."""
    return level + 1 if level < level_count(snapshot) else None


def route_problems(levels: Sequence[Sequence[UUID]], users: Mapping[UUID, CompanyUserInfo]) -> dict[str, str]:
    """BR-02, EC-04: the problems of a route to save, keyed by the API field; empty when the route is valid.

    `users` are the users of the caller's company (row-level security), active or not.
    """
    if not 1 <= len(levels) <= MAX_LEVELS:
        return {"levels": f"A route has 1 to {MAX_LEVELS} levels."}
    problems: dict[str, str] = {}
    seen: set[UUID] = set()
    for index, approver_ids in enumerate(levels):
        field = f"levels[{index}].approverIds"
        if not approver_ids:
            problems[field] = f"Level {index + 1} needs at least one approver."
            continue
        for user_id in approver_ids:
            user = users.get(user_id)
            if user is None:
                problems[field] = f"Level {index + 1} names a user who is not in your company."
            elif not user.active:
                problems[field] = f"{user.display_name} can no longer sign in."
            elif user_id in seen:
                problems[field] = (
                    f"{user.display_name} is named more than once; a person decides one level only."
                )
            seen.add(user_id)
    return problems


class Verdict(StrEnum):
    NAMED = "NAMED"
    FALLBACK = "FALLBACK"
    FORBIDDEN = "FORBIDDEN"


def decision_verdict(
    snapshot: RouteSnapshot | None,
    level: int,
    user_id: UUID,
    role: Role,
    decided_levels: Mapping[UUID, int],
) -> Verdict:
    """BR-06, BR-07: may the user decide at `level` now?

    `decided_levels` maps each user who decided a level of the invoice to that level. Nobody decides two
    levels, also not as a fallback (DEC-078). On the default route every Accounting Manager is an approver
    of level 1.
    """
    if user_id in decided_levels and decided_levels[user_id] != level:
        return Verdict.FORBIDDEN
    named = named_approvers(snapshot, level)
    if named is None:
        return Verdict.NAMED if role is Role.ACCOUNTING_MANAGER else Verdict.FORBIDDEN
    if user_id in named:
        return Verdict.NAMED
    return Verdict.FALLBACK if role is Role.ACCOUNTING_MANAGER else Verdict.FORBIDDEN
