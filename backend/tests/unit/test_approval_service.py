"""SAPS-22 and SAPS-55 approval use case with in-memory ports."""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal as D
from uuid import UUID, uuid4

import pytest

from saps.application.approval import ApprovalService, can_decide_approval
from saps.application.exception_handling import ConflictError, ForbiddenError, UnprocessableError
from saps.application.invoices import InvoiceNotFoundError
from saps.domain.approval_routes import RouteApprover, RouteLevel, RouteSnapshot
from saps.domain.exception_handling import InvoiceData
from saps.domain.invoices import ApprovalDecision, InvoiceStatus, NotificationType
from saps.domain.users import CurrentUser, Role
from saps.ports.exception_handling import InvoiceForHandling
from tests.fakes import NOW, MemoryQueue

MANAGER = CurrentUser(uuid4(), uuid4(), "manager1", "Manager", Role.ACCOUNTING_MANAGER)
MEMBERS = [uuid4(), uuid4()]
DATA = InvoiceData("V001", "Alpha", "INV-1", None, None, None, D("495"), ())


def _user(role: Role = Role.ACCOUNTING_MEMBER, name: str = "member") -> CurrentUser:
    return CurrentUser(uuid4(), MANAGER.tenant_id, name, name.title(), role)


def _route(*levels: list[CurrentUser]) -> RouteSnapshot:
    return RouteSnapshot(
        tuple(
            RouteLevel(n, tuple(RouteApprover(u.user_id, u.display_name) for u in users))
            for n, users in enumerate(levels, start=1)
        )
    )


def _invoice(
    status: InvoiceStatus = InvoiceStatus.PENDING_APPROVAL,
    route: RouteSnapshot | None = None,
    level: int | None = 1,
    decided: dict[UUID, int] | None = None,
) -> InvoiceForHandling:
    return InvoiceForHandling(
        uuid4(),
        MANAGER.tenant_id,
        status,
        None,
        NOW,
        "INV-1",
        "Alpha",
        "inv.pdf",
        D("495"),
        D("300"),
        DATA,
        (),
        approval_snapshot=route,
        approval_level=level if status is InvoiceStatus.PENDING_APPROVAL else None,
        decided_levels=decided or {},
    )


class FakeRepo:
    def __init__(self, invoice: InvoiceForHandling | None) -> None:
        self.invoice = invoice
        self.decision: tuple[ApprovalDecision, str | None, InvoiceStatus, str] | None = None
        self.detail: tuple[int, int, int | None, bool] | None = None
        self.asked: list[int] = []
        self.notified: list[tuple[list[UUID], NotificationType, str]] = []

    async def lock_invoice(self, tenant_id: UUID, invoice_id: UUID) -> InvoiceForHandling | None:
        return self.invoice

    async def record_decision(
        self,
        invoice: InvoiceForHandling,
        decision: ApprovalDecision,
        comment: str | None,
        *,
        status: InvoiceStatus,
        level: int,
        level_count: int,
        next_level: int | None,
        as_fallback: bool,
        user_id: UUID,
        actor: str,
        now: datetime,
    ) -> None:
        assert now == NOW
        self.decision = (decision, comment, status, actor)
        self.detail = (level, level_count, next_level, as_fallback)

    async def approval_recipients(self, tenant_id: UUID, invoice_id: UUID, level: int) -> list[UUID]:
        self.asked.append(level)
        return MEMBERS

    async def active_user_ids(self, tenant_id: UUID, role: Role) -> list[UUID]:
        return MEMBERS

    async def add_notifications(
        self,
        tenant_id: UUID,
        invoice_id: UUID,
        recipients: Sequence[UUID],
        kind: NotificationType,
        message: str,
    ) -> None:
        self.notified.append((list(recipients), kind, message))


class Reader:
    """The invoice as read back after the commit."""

    async def get(self, tenant_id: UUID, invoice_id: UUID) -> str:
        return f"view of {invoice_id}"


def _service(repo: FakeRepo, queue: MemoryQueue | None = None) -> ApprovalService:
    @asynccontextmanager
    async def unit_of_work() -> AsyncIterator[FakeRepo]:
        yield repo

    return ApprovalService(unit_of_work, Reader(), queue or MemoryQueue(), lambda: NOW)  # type: ignore[arg-type]


async def test_approval_goes_to_posting_and_queues_the_posting() -> None:  # SAPS-49 BR-01, DEC-063
    repo, queue = FakeRepo(_invoice()), MemoryQueue()
    invoice_id = repo.invoice.id  # type: ignore[union-attr]
    view = await _service(repo, queue).decide(MANAGER, invoice_id, ApprovalDecision.APPROVED, " Fine. ", 1)
    assert view == f"view of {invoice_id}"
    assert repo.decision == (ApprovalDecision.APPROVED, "Fine.", InvoiceStatus.POSTING, "manager1")
    assert repo.notified == [] and queue.posting == [invoice_id]  # nobody is notified (BR-08)
    assert queue.tenant_of[invoice_id] == MANAGER.tenant_id
    assert repo.detail == (1, 1, None, False)  # the default route: one level, a manager is its approver


async def test_a_failed_send_of_the_posting_does_not_fail_the_approval(
    caplog: pytest.LogCaptureFixture,
) -> None:  # BR-12: the sweeper recovers it
    caplog.set_level("WARNING", logger="saps.approval")
    repo = FakeRepo(_invoice())
    await _service(repo, MemoryQueue(fail=True)).decide(
        MANAGER, repo.invoice.id, ApprovalDecision.APPROVED, None, 1
    )  # type: ignore[union-attr]
    assert repo.decision is not None and [r.getMessage() for r in caplog.records] == ["posting_not_sent"]


async def test_rejection_needs_a_comment_and_notifies_nobody() -> None:  # BR-05, EC-02, DEC-040
    repo, queue = FakeRepo(_invoice()), MemoryQueue()
    for comment in (None, " "):
        with pytest.raises(UnprocessableError, match="comment is required"):
            await _service(repo).decide(MANAGER, repo.invoice.id, ApprovalDecision.REJECTED, comment, 1)  # type: ignore[union-attr]
    assert repo.decision is None
    await _service(repo, queue).decide(MANAGER, repo.invoice.id, ApprovalDecision.REJECTED, "PO is wrong.", 1)  # type: ignore[union-attr]
    assert repo.decision == (ApprovalDecision.REJECTED, "PO is wrong.", InvoiceStatus.REJECTED, "manager1")
    assert repo.notified == [] and queue.posting == []


@pytest.mark.parametrize(
    "status", [InvoiceStatus.EXCEPTION, InvoiceStatus.PENDING_REVIEW, InvoiceStatus.REJECTED]
)
async def test_only_invoices_waiting_for_approval_can_be_decided(status: InvoiceStatus) -> None:  # EC-04
    repo = FakeRepo(_invoice(status))
    with pytest.raises(ConflictError, match="does not wait for approval"):
        await _service(repo).decide(MANAGER, repo.invoice.id, ApprovalDecision.APPROVED, None, 1)  # type: ignore[union-attr]
    assert repo.decision is None


async def test_unknown_invoice() -> None:
    with pytest.raises(InvoiceNotFoundError):
        await _service(FakeRepo(None)).decide(MANAGER, uuid4(), ApprovalDecision.APPROVED, None, 1)


# --- several levels (SAPS-55) ------------------------------------------------------------------------------

M1, M2, M3, BOSS = (
    _user(name="member1"),
    _user(name="member2"),
    _user(name="member3"),
    _user(Role.ACCOUNTING_MANAGER, "manager1"),
)
ROUTE = _route([M1, M2], [M3], [BOSS])  # the example of the Product Owner (MTG-20270301-15)


async def test_an_approval_below_the_last_level_moves_to_the_next_level_and_asks_its_approvers() -> None:
    repo, queue = FakeRepo(_invoice(route=ROUTE)), MemoryQueue()
    await _service(repo, queue).decide(M2, repo.invoice.id, ApprovalDecision.APPROVED, None, 1)  # type: ignore[union-attr]
    assert repo.decision == (ApprovalDecision.APPROVED, None, InvoiceStatus.PENDING_APPROVAL, "member2")
    assert repo.detail == (1, 3, 2, False)  # BR-06: still pending, level 2 next
    assert repo.asked == [2] and [n[1] for n in repo.notified] == [NotificationType.APPROVAL_REQUESTED]
    assert queue.posting == []  # BR-08


async def test_the_last_level_posts_the_invoice() -> None:
    repo, queue = (
        FakeRepo(_invoice(route=ROUTE, level=3, decided={M1.user_id: 1, M3.user_id: 2})),
        MemoryQueue(),
    )
    await _service(repo, queue).decide(BOSS, repo.invoice.id, ApprovalDecision.APPROVED, None, 3)  # type: ignore[union-attr]
    assert repo.decision == (ApprovalDecision.APPROVED, None, InvoiceStatus.POSTING, "manager1")
    assert repo.detail == (3, 3, None, False) and queue.posting == [repo.invoice.id]  # type: ignore[union-attr]
    assert repo.asked == []


async def test_a_rejection_at_a_middle_level_is_final() -> None:  # DEC-014
    repo, queue = FakeRepo(_invoice(route=ROUTE, level=2, decided={M1.user_id: 1})), MemoryQueue()
    await _service(repo, queue).decide(M3, repo.invoice.id, ApprovalDecision.REJECTED, "No.", 2)  # type: ignore[union-attr]
    assert repo.decision == (ApprovalDecision.REJECTED, "No.", InvoiceStatus.REJECTED, "member3")
    assert repo.detail == (2, 3, None, False) and queue.posting == [] and repo.asked == []


async def test_a_manager_who_is_not_named_decides_as_a_fallback() -> None:  # DEC-078
    repo = FakeRepo(_invoice(route=ROUTE))
    await _service(repo).decide(MANAGER, repo.invoice.id, ApprovalDecision.APPROVED, None, 1)  # type: ignore[union-attr]
    assert repo.detail == (1, 3, 2, True)


async def test_a_member_who_is_not_named_cannot_decide() -> None:  # EC-02
    repo = FakeRepo(_invoice(route=ROUTE))
    with pytest.raises(ForbiddenError):
        await _service(repo).decide(M3, repo.invoice.id, ApprovalDecision.APPROVED, None, 1)  # type: ignore[union-attr]
    assert repo.decision is None


async def test_nobody_decides_two_levels_of_one_invoice_also_not_as_a_fallback() -> None:  # BR-07, EC-03
    repo = FakeRepo(_invoice(route=ROUTE, level=3, decided={M1.user_id: 1, MANAGER.user_id: 2}))
    for user in (M1, MANAGER):
        with pytest.raises(ForbiddenError):
            await _service(repo).decide(user, repo.invoice.id, ApprovalDecision.APPROVED, None, 3)  # type: ignore[union-attr]
    assert repo.decision is None


async def test_a_stale_level_is_a_conflict() -> None:  # EC-01
    repo = FakeRepo(_invoice(route=ROUTE, level=2, decided={M1.user_id: 1}))
    with pytest.raises(ConflictError, match="Level 1 no longer waits"):
        await _service(repo).decide(M2, repo.invoice.id, ApprovalDecision.APPROVED, None, 1)  # type: ignore[union-attr]


async def test_a_member_cannot_decide_on_the_default_route() -> None:
    repo = FakeRepo(_invoice())
    with pytest.raises(ForbiddenError):
        await _service(repo).decide(M1, repo.invoice.id, ApprovalDecision.APPROVED, None, 1)  # type: ignore[union-attr]


def test_the_flag_for_the_web_app_follows_the_same_rules() -> None:  # BR-06, BR-07
    from saps.ports.invoices import InvoiceView

    def view(**changes: object) -> InvoiceView:
        base = dict(
            status=InvoiceStatus.PENDING_APPROVAL,
            approval_snapshot=ROUTE,
            approval_level=1,
            decided_levels={},
        )
        return type("V", (), {**base, **changes})()  # type: ignore[return-value]

    assert can_decide_approval(view(), M1) and can_decide_approval(view(), BOSS)  # named; fallback
    assert not can_decide_approval(view(), M3)
    assert not can_decide_approval(view(decided_levels={M1.user_id: 2}), M1)
    assert not can_decide_approval(view(status=InvoiceStatus.POSTING, approval_level=None), BOSS)
