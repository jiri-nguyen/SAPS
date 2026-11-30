"""Human review of non-PO invoices (SAPS-50, DEC-074 to DEC-076). Pure domain code (ADR-0001)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from saps.domain.invoices import ApprovalReason
from saps.domain.matching import DELAY_MONTHS, months_before


@dataclass(frozen=True)
class AccountingValue:
    code: str
    name: str


@dataclass(frozen=True)
class AccountingValues:
    """The valid GL accounts and cost centers of a company, from the ERP (DEC-074)."""

    gl_accounts: tuple[AccountingValue, ...] = ()
    cost_centers: tuple[AccountingValue, ...] = ()

    @property
    def gl_codes(self) -> frozenset[str]:
        return frozenset(v.code for v in self.gl_accounts)

    @property
    def cost_center_codes(self) -> frozenset[str]:
        return frozenset(v.code for v in self.cost_centers)


@dataclass(frozen=True)
class AssignedLine:
    """The accounting assignment of one line, in the order of the invoice (field names use its index)."""

    line_number: int
    gl_account: str | None
    cost_center: str | None


def invalid_assignments(lines: Sequence[AssignedLine], values: AccountingValues) -> dict[str, str]:
    """SAPS-50 BR-02, EC-02: a value that is set but not in the company's list. Keys are API field names."""
    errors: dict[str, str] = {}
    for index, line in enumerate(lines):
        if line.gl_account and line.gl_account not in values.gl_codes:
            errors[f"lines[{index}].glAccount"] = (
                f"Line {line.line_number}: GL account {line.gl_account} is not valid for the company."
            )
        if line.cost_center and line.cost_center not in values.cost_center_codes:
            errors[f"lines[{index}].costCenter"] = (
                f"Line {line.line_number}: cost center {line.cost_center} is not valid for the company."
            )
    return errors


def review_problems(
    invoice_date: date | None, lines: Sequence[AssignedLine], values: AccountingValues
) -> dict[str, str]:
    """SAPS-50 BR-03, EC-01: what must be completed before the review is confirmed (all at once)."""
    problems: dict[str, str] = {}
    if invoice_date is None:
        problems["invoiceDate"] = "Enter the invoice date."
    if not lines:
        problems["lines"] = "The invoice has no lines."
    for index, line in enumerate(lines):
        if not line.gl_account:
            problems[f"lines[{index}].glAccount"] = f"Line {line.line_number}: choose a GL account."
        if not line.cost_center:
            problems[f"lines[{index}].costCenter"] = f"Line {line.line_number}: choose a cost center."
    problems.update(invalid_assignments(lines, values))
    return problems


def approval_reasons(
    total_amount: Decimal | None, threshold: Decimal, invoice_date: date | None, today: date
) -> list[ApprovalReason]:
    """SAPS-50 BR-05 (DEC-075): above the threshold (or no total), or more than 3 months before today."""
    reasons: list[ApprovalReason] = []
    if total_amount is None or total_amount > threshold:
        reasons.append(ApprovalReason.ABOVE_THRESHOLD)
    if invoice_date is not None and invoice_date < months_before(today, DELAY_MONTHS):
        reasons.append(ApprovalReason.DELAYED_INVOICE)
    return reasons
