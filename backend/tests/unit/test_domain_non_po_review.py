"""SAPS-50: completeness of the review and the reasons for the manager (TS-01, TS-02)."""

from datetime import date
from decimal import Decimal as D

import pytest

from saps.domain.invoices import ApprovalReason as R
from saps.domain.non_po_review import (
    AccountingValue,
    AccountingValues,
    AssignedLine,
    approval_reasons,
    invalid_assignments,
    review_problems,
)

VALUES = AccountingValues(
    (AccountingValue("640000", "Consulting"), AccountingValue("641000", "Facility")),
    (AccountingValue("CC-1000", "Finance"),),
)
TODAY = date(2027, 6, 30)


def test_a_complete_review_has_no_problems() -> None:
    lines = [AssignedLine(1, "640000", "CC-1000"), AssignedLine(2, "641000", "CC-1000")]
    assert review_problems(date(2027, 6, 1), lines, VALUES) == {}


def test_every_missing_item_is_named() -> None:  # BR-03, EC-01
    lines = [AssignedLine(1, None, "CC-1000"), AssignedLine(2, "640000", "")]
    assert review_problems(None, lines, VALUES) == {
        "invoiceDate": "Enter the invoice date.",
        "lines[0].glAccount": "Line 1: choose a GL account.",
        "lines[1].costCenter": "Line 2: choose a cost center.",
    }
    assert review_problems(date(2027, 6, 1), [], VALUES) == {"lines": "The invoice has no lines."}


def test_values_outside_the_company_list_are_invalid() -> None:  # BR-02, EC-02
    lines = [AssignedLine(3, "999999", "CC-9")]
    expected = {
        "lines[0].glAccount": "Line 3: GL account 999999 is not valid for the company.",
        "lines[0].costCenter": "Line 3: cost center CC-9 is not valid for the company.",
    }
    assert invalid_assignments(lines, VALUES) == expected
    assert review_problems(date(2027, 6, 1), lines, VALUES) == expected
    assert invalid_assignments([AssignedLine(1, None, None)], VALUES) == {}  # empty is fine while reviewing


@pytest.mark.parametrize(
    ("total", "invoice_date", "expected"),
    [
        (D("300.00"), date(2027, 3, 30), []),  # at the threshold, exactly 3 months: none (EC-04)
        (D("300.01"), date(2027, 6, 1), [R.ABOVE_THRESHOLD]),
        (None, date(2027, 6, 1), [R.ABOVE_THRESHOLD]),  # no total: the manager decides
        (D("100"), date(2027, 3, 29), [R.DELAYED_INVOICE]),
        (D("450"), date(2026, 1, 20), [R.ABOVE_THRESHOLD, R.DELAYED_INVOICE]),  # EC-05
        (D("100"), None, []),
    ],
)
def test_approval_reasons(total: D | None, invoice_date: date | None, expected: list[R]) -> None:  # BR-05
    assert approval_reasons(total, D("300"), invoice_date, TODAY) == expected
