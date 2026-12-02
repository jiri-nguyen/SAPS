"""Approval use case (SAPS-22, SAPS-55): an approver decides the current level of a PendingApproval invoice.

One transaction with the invoice row locked. Check order:
404 (tenant), 409 (status not PendingApproval, or the level is not the current one: another approver was
first, SAPS-55 EC-01), 403 (not an approver of the level, or the user decided another level, EC-02, EC-03),
422 (comment). An approval below the last level keeps the invoice in PendingApproval at the next level; at the
last level it sends `post_invoice` after the commit (SAPS-49 BR-01); a failed send is recovered by the sweeper
(BR-12).
"""

import logging
from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from saps.application.exception_handling import ConflictError, ForbiddenError, UnprocessableError
from saps.application.invoices import InvoiceNotFoundError
from saps.application.notifications import notify_status
from saps.domain.approval import NEXT_STATUS, CommentRequiredError, checked_comment
from saps.domain.approval_routes import Verdict, decision_verdict, level_count, next_level
from saps.domain.duplicates import STATUS_LABEL
from saps.domain.invoices import ApprovalDecision, InvoiceStatus, ensure_transition
from saps.domain.users import CurrentUser
from saps.ports.exception_handling import ApprovalUnitOfWork
from saps.ports.invoices import InvoiceReader, InvoiceView
from saps.ports.job_queue import JobQueuePort

log = logging.getLogger("saps.approval")


def can_decide_approval(view: InvoiceView, user: CurrentUser) -> bool:
    """SAPS-55 BR-06, BR-07: may the caller approve or reject at the current level now? Shown as a flag so the
    Web App needs no routing rules of its own."""
    if view.status is not InvoiceStatus.PENDING_APPROVAL or view.approval_level is None:
        return False
    verdict = decision_verdict(
        view.approval_snapshot, view.approval_level, user.user_id, user.role, view.decided_levels
    )
    return verdict is not Verdict.FORBIDDEN


class ApprovalService:
    def __init__(
        self,
        unit_of_work: ApprovalUnitOfWork,
        reader: InvoiceReader,
        queue: JobQueuePort,
        clock: Callable[[], datetime],
    ) -> None:
        self._uow = unit_of_work
        self._reader = reader
        self._queue = queue
        self._clock = clock

    async def decide(
        self, user: CurrentUser, invoice_id: UUID, decision: ApprovalDecision, comment: str | None, level: int
    ) -> InvoiceView:
        async with self._uow() as repo:
            invoice = await repo.lock_invoice(user.tenant_id, invoice_id)
            if invoice is None:
                raise InvoiceNotFoundError(invoice_id)
            if invoice.status is not InvoiceStatus.PENDING_APPROVAL:  # EC-04; EC-01: the first decision wins
                raise ConflictError(
                    f"The invoice does not wait for approval (status {STATUS_LABEL[invoice.status]})."
                )
            if invoice.approval_level != level:  # EC-01: a stale page, or another approver decided the level
                raise ConflictError(f"Level {level} no longer waits for a decision.")
            verdict = decision_verdict(
                invoice.approval_snapshot, level, user.user_id, user.role, invoice.decided_levels
            )
            if verdict is Verdict.FORBIDDEN:  # EC-02, EC-03
                raise ForbiddenError("You cannot decide this level of the invoice.")
            try:
                text = checked_comment(decision, comment)
            except CommentRequiredError as exc:
                raise UnprocessableError(str(exc)) from exc
            count = level_count(invoice.approval_snapshot)
            following = (
                next_level(invoice.approval_snapshot, level)
                if decision is ApprovalDecision.APPROVED
                else None
            )
            status = InvoiceStatus.PENDING_APPROVAL if following else NEXT_STATUS[decision]
            if status is not invoice.status:
                ensure_transition(invoice.status, status)
            await repo.record_decision(
                invoice,
                decision,
                text,
                status=status,
                level=level,
                level_count=count,
                next_level=following,
                as_fallback=verdict is Verdict.FALLBACK,
                user_id=user.user_id,
                actor=user.username,
                now=self._clock(),
            )
            if following:  # the approvers of the next level are asked (BR-08)
                await notify_status(repo, invoice, InvoiceStatus.PENDING_APPROVAL, [], level=following)
            log.info(
                "approval_level_decided",
                extra={
                    "invoice_id": str(invoice_id),
                    "level": level,
                    "decision": decision.value,
                    "fallback": verdict is Verdict.FALLBACK,
                },
            )
        if decision is ApprovalDecision.APPROVED and not following:  # a rejection notifies nobody (DEC-040)
            try:
                await self._queue.send_post_invoice(invoice_id, user.tenant_id)
            except Exception:  # the invoice stays in Posting until the sweeper re-sends the message
                log.warning("posting_not_sent", extra={"invoice_id": str(invoice_id)})
        view = await self._reader.get(user.tenant_id, invoice_id)
        if view is None:  # pragma: no cover - read right after a committed change in the same tenant
            raise InvoiceNotFoundError(invoice_id)
        return view
