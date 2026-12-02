"""API schemas; JSON properties are camelCase (OpenAPI contract conventions)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic.alias_generators import to_camel

from saps.application.processing_calendar import CalendarStatus
from saps.domain.approval_routes import CompanyUserInfo
from saps.domain.invoices import (
    ApprovalDecision,
    ApprovalReason,
    ExceptionCode,
    ExceptionStatus,
    InvoiceStatus,
    InvoiceType,
    MatchStatus,
    NotificationType,
)
from saps.domain.mail_intake import IntakeChannel
from saps.domain.matching import MatchingRules
from saps.domain.non_po_review import AccountingValues as DomainAccountingValues
from saps.domain.processing_calendar import CalendarRule as DomainRule
from saps.domain.processing_calendar import RuleKind
from saps.domain.users import CurrentUser, Role
from saps.ports.approval_routes import SavedRoute
from saps.ports.invoices import InvoiceEventView, InvoiceSummaryView, InvoiceView
from saps.ports.matching_settings import MatchingSettingsView
from saps.ports.notifications import NotificationPage as NotificationPageView


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class SignOut(CamelModel):
    """Where the browser goes next to end the Identity Provider session too (SAPS-44 BR-06)."""

    logout_url: str


class UserAccount(CamelModel):
    id: UUID
    username: str
    display_name: str
    role: Role
    company_name: str

    @classmethod
    def from_user(cls, user: CurrentUser) -> UserAccount:
        return cls(
            id=user.user_id,
            username=user.username,
            display_name=user.display_name,
            role=user.role,
            company_name=user.company_name,
        )


class _ReadModel(CamelModel):
    """Built from the read model dataclasses of `saps.ports.invoices`; decimals are JSON strings."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class UserAccountRef(_ReadModel):
    id: UUID
    display_name: str


class InvoiceFile(_ReadModel):
    name: str
    content_type: str
    size_bytes: int
    sha256: str


class InvoiceLine(_ReadModel):
    id: UUID
    line_number: int
    description: str | None
    po_number: str | None
    po_line_number: int | None
    quantity: Decimal | None
    unit_price: Decimal | None
    line_amount: Decimal | None
    do_number: str | None
    matched_do_number: str | None
    gl_account: str | None
    cost_center: str | None
    match_status: MatchStatus
    pir_unit_price: Decimal | None
    po_unit_price: Decimal | None
    expected_quantity: Decimal | None


class InvoiceException(_ReadModel):
    id: UUID
    code: ExceptionCode
    message: str
    status: ExceptionStatus
    invoice_line_id: UUID | None
    resolved_by: UserAccountRef | None
    resolved_at: datetime | None
    created_at: datetime


class Approval(_ReadModel):
    id: UUID
    decision: ApprovalDecision
    comment: str | None
    decided_by: UserAccountRef
    decided_at: datetime
    level: int
    as_fallback: bool


class InvoiceApprovalLevel(_ReadModel):
    level: int
    approvers: list[UserAccountRef]
    decision: Approval | None


class InvoiceApprovalRoute(_ReadModel):
    """OpenAPI `InvoiceApprovalRoute`: the route of the invoice with the decision per level (SAPS-55)."""

    default_route: bool
    current_level: int | None
    levels: list[InvoiceApprovalLevel]


class InvoiceSource(_ReadModel):
    """OpenAPI `InvoiceSource` (SAPS-45)."""

    channel: IntakeChannel
    mail_from: str | None = None
    mail_subject: str | None = None
    mail_received_at: datetime | None = None


class Invoice(_ReadModel):
    """OpenAPI `Invoice`."""

    id: UUID
    status: InvoiceStatus
    invoice_type: InvoiceType | None
    vendor_code: str | None
    vendor_name: str | None
    invoice_number: str | None
    invoice_date: date | None
    currency: str
    subtotal_amount: Decimal | None
    tax_amount: Decimal | None
    total_amount: Decimal | None
    requires_approval: bool | None
    price_tolerance_applied: Decimal | None
    approval_threshold_applied: Decimal | None
    assigned_to: UserAccountRef | None
    uploaded_by: UserAccountRef | None
    source: InvoiceSource
    file: InvoiceFile
    rejected_reason: str | None
    erp_document_number: str | None
    posted_at: datetime | None
    approval_reasons: list[ApprovalReason] | None
    lines: list[InvoiceLine]
    exceptions: list[InvoiceException]
    approval: Approval | None
    approval_route: InvoiceApprovalRoute | None = None
    can_decide_approval: bool = False
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_view(cls, view: InvoiceView, *, can_decide_approval: bool = False) -> Invoice:
        return cls.model_validate(view).model_copy(update={"can_decide_approval": can_decide_approval})


class InvoiceSummary(_ReadModel):
    """OpenAPI `InvoiceSummary` (queue rows)."""

    id: UUID
    status: InvoiceStatus
    invoice_type: InvoiceType | None
    vendor_name: str | None
    invoice_number: str | None
    total_amount: Decimal | None
    currency: str
    open_exception_codes: list[ExceptionCode]
    assigned_to: UserAccountRef | None
    updated_at: datetime
    invoice_date: date | None
    channel: IntakeChannel
    uploaded_at: datetime

    @classmethod
    def from_view(cls, view: InvoiceSummaryView) -> InvoiceSummary:
        return cls.model_validate(view)


class InvoiceSummaryPage(CamelModel):
    items: list[InvoiceSummary]
    next_page_token: str | None


class InvoiceEvent(_ReadModel):
    id: UUID
    status_from: InvoiceStatus | None
    status_to: InvoiceStatus
    action: str
    actor: str
    details: dict[str, Any] | None
    occurred_at: datetime

    @classmethod
    def from_view(cls, view: InvoiceEventView) -> InvoiceEvent:
        return cls.model_validate(view)


class InvoiceEventPage(CamelModel):
    items: list[InvoiceEvent]
    next_page_token: str | None


# --- requests of exception handling (SAPS-20) ----------------------------------------------------------

PoNumberText = Annotated[str, Field(pattern=r"^[0-9]{7}$")]
Money = Annotated[Decimal, Field(max_digits=18, decimal_places=2)]
UnitPrice = Annotated[Decimal, Field(max_digits=18, decimal_places=4)]
Quantity = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=3)]


class InvoiceLineUpdate(CamelModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    line_number: int = Field(ge=1)
    description: str | None = Field(default=None, max_length=500)
    po_number: PoNumberText | None = None
    po_line_number: int | None = Field(default=None, ge=1)
    quantity: Quantity | None = None
    unit_price: UnitPrice | None = None
    line_amount: Money | None = None
    do_number: str | None = Field(default=None, max_length=50)
    gl_account: str | None = Field(default=None, max_length=20)
    cost_center: str | None = Field(default=None, max_length=20)


class InvoiceUpdate(CamelModel):
    """Corrections: fields not sent stay unchanged; `lines`, when sent, replaces all lines (SAPS-20 BR-04)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    vendor_code: Annotated[str, Field(min_length=1, max_length=20)] | None = None
    vendor_name: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    invoice_number: Annotated[str, Field(min_length=1, max_length=50)] | None = None
    invoice_date: date | None = None
    subtotal_amount: Money | None = None
    tax_amount: Money | None = None
    total_amount: Money | None = None
    lines: list[InvoiceLineUpdate] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _not_empty_and_not_null(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change.")
        nulls = [name for name in self.model_fields_set if getattr(self, name) is None]
        if nulls:
            raise ValueError(f"These fields cannot be null: {', '.join(sorted(nulls))}.")
        return self

    def header(self) -> dict[str, Any]:
        """Only the header fields that were sent."""
        return {name: getattr(self, name) for name in self.model_fields_set if name != "lines"}


class RejectionCreate(CamelModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ApprovalCreate(CamelModel):
    """The manager's decision (SAPS-22); a comment is required when rejecting (checked by the service)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    decision: ApprovalDecision
    level: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class CompanyUser(CamelModel):
    id: UUID
    display_name: str
    role: Role
    active: bool

    @classmethod
    def of(cls, user: CompanyUserInfo) -> Self:
        return cls(id=user.user_id, display_name=user.display_name, role=user.role, active=user.active)


class ApprovalRouteLevel(CamelModel):
    level: int
    approvers: list[CompanyUser]


class ApprovalRoute(CamelModel):
    """`getApprovalRoutes` item: `levels` is null for the default route (DEC-079)."""

    invoice_type: InvoiceType
    levels: list[ApprovalRouteLevel] | None
    updated_at: datetime | None
    updated_by: str | None

    @classmethod
    def of(cls, invoice_type: InvoiceType, saved: SavedRoute | None) -> Self:
        if saved is None:
            return cls(invoice_type=invoice_type, levels=None, updated_at=None, updated_by=None)
        levels = [
            ApprovalRouteLevel(level=number, approvers=[CompanyUser.of(u) for u in users])
            for number, users in enumerate(saved.levels, start=1)
        ]
        return cls(
            invoice_type=invoice_type, levels=levels, updated_at=saved.updated_at, updated_by=saved.updated_by
        )


class ApprovalRoutes(CamelModel):
    approval_threshold_usd: Decimal
    routes: list[ApprovalRoute]


class ApprovalRouteLevelUpdate(CamelModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    approver_ids: list[UUID] = Field(max_length=100)


class ApprovalRouteUpdate(CamelModel):
    """The whole route of one invoice type; the count and the approvers are checked by the service (422)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    levels: list[ApprovalRouteLevelUpdate] = Field(max_length=20)


class ApprovalRouteSaved(CamelModel):
    route: ApprovalRoute
    waiting_invoices: int


class MatchingSettings(CamelModel):
    """`getMatchingSettings` / `updateMatchingSettings` answer; decimals are JSON strings."""

    price_tolerance_usd: Decimal
    approval_threshold_usd: Decimal
    updated_at: datetime
    updated_by: str

    @classmethod
    def from_view(cls, view: MatchingSettingsView) -> Self:
        return cls(
            price_tolerance_usd=view.rules.price_tolerance,
            approval_threshold_usd=view.rules.approval_threshold,
            updated_at=view.updated_at,
            updated_by=view.updated_by,
        )


class MatchingSettingsUpdate(CamelModel):
    """Both values together (SAPS-28 BR-03). Patterns of the contract: UnitPrice (4 decimals), Amount (2)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    price_tolerance_usd: Annotated[str, Field(pattern=r"^-?\d{1,14}(\.\d{1,4})?$")]
    approval_threshold_usd: Annotated[str, Field(pattern=r"^-?\d{1,16}(\.\d{1,2})?$")]

    def rules(self) -> MatchingRules:
        return MatchingRules(Decimal(self.price_tolerance_usd), Decimal(self.approval_threshold_usd))


class CalendarRule(CamelModel):
    """OpenAPI `CalendarRule` (SAPS-52 BR-01); which fields a kind needs is checked by the domain (EC-10)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    kind: RuleKind
    from_day: int | None = None
    to_day: int | None = None
    weekday: int | None = None
    day: date | None = Field(default=None, alias="date")  # `date` would hide the type in this class
    label: Annotated[str, StringConstraints(strip_whitespace=True)] | None = None

    @classmethod
    def from_rule(cls, rule: DomainRule) -> Self:
        return cls(
            kind=rule.kind,
            from_day=rule.from_day,
            to_day=rule.to_day,
            weekday=rule.weekday,
            day=rule.day,
            label=rule.label,
        )

    def rule(self) -> DomainRule:
        return DomainRule(self.kind, self.from_day, self.to_day, self.weekday, self.day, self.label)


class ProcessingCalendar(CamelModel):
    rules: list[CalendarRule]
    time_zone: str
    closed_today: bool
    open_again_on: date | None
    updated_at: datetime | None
    updated_by: str | None

    @classmethod
    def from_status(cls, status: CalendarStatus) -> Self:
        view = status.view
        return cls(
            rules=[CalendarRule.from_rule(r) for r in view.rules],
            time_zone=view.time_zone,
            closed_today=status.closed_today,
            open_again_on=status.open_again_on,
            updated_at=view.updated_at,
            updated_by=view.updated_by,
        )


class ProcessingCalendarUpdate(CamelModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    rules: list[CalendarRule]


class Notification(_ReadModel):
    id: UUID
    type: NotificationType
    invoice_id: UUID
    message: str
    read_at: datetime | None
    created_at: datetime


class NotificationPage(CamelModel):
    items: list[Notification]
    next_page_token: str | None
    unread_count: int

    @classmethod
    def from_view(cls, page: NotificationPageView) -> Self:
        return cls(
            items=[Notification.model_validate(item) for item in page.items],
            next_page_token=page.next_page_token,
            unread_count=page.unread_count,
        )


class AccountingValue(CamelModel):
    code: str
    name: str


class AccountingValues(CamelModel):
    """getAccountingValues (SAPS-50)."""

    gl_accounts: list[AccountingValue]
    cost_centers: list[AccountingValue]

    @classmethod
    def of(cls, values: DomainAccountingValues) -> AccountingValues:
        return cls(
            gl_accounts=[AccountingValue(code=v.code, name=v.name) for v in values.gl_accounts],
            cost_centers=[AccountingValue(code=v.code, name=v.name) for v in values.cost_centers],
        )
