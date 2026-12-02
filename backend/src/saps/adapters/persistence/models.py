"""ORM models (docs/02-architecture/data-model.md). Each tenant-owned table carries tenant_id (ADR-0007)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from saps.adapters.persistence.db import Base
from saps.domain.invoices import (
    ApprovalDecision,
    ExceptionCode,
    ExceptionStatus,
    InvoiceStatus,
    InvoiceType,
    MatchStatus,
    NotificationType,
)
from saps.domain.mail_intake import InboundMailStatus, IntakeChannel
from saps.domain.processing_calendar import RuleKind
from saps.domain.users import Role


def _enum[E: StrEnum](enum: type[E], name: str) -> Enum:
    """Enums are stored as strings (no native PostgreSQL type), so adding a value needs no type migration."""
    return Enum(enum, native_enum=False, length=30, name=name)


class AuditMixin:
    """Audit columns of every table (data model §4.1)."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str] = mapped_column(String(100), server_default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    updated_by: Mapped[str] = mapped_column(String(100), server_default="system")


class Tenant(AuditMixin, Base):
    __tablename__ = "tenant"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    # Company details (SAPS-42): the code selects the ERP data; the others serve SSO, mailbox intake and
    # the processing calendar.
    code: Mapped[str] = mapped_column(String(20), unique=True)
    email_domain: Mapped[str | None] = mapped_column(String(255), unique=True)
    keycloak_group: Mapped[str | None] = mapped_column(String(255), unique=True)
    mailbox_address: Mapped[str | None] = mapped_column(String(320), unique=True)
    time_zone: Mapped[str] = mapped_column(String(64), server_default="UTC")


class UserAccount(AuditMixin, Base):
    __tablename__ = "user_account"
    __table_args__ = (
        UniqueConstraint("idp_issuer", "idp_subject", name="uq_user_account_idp_issuer_idp_subject"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    # The identity in the Identity Provider (SAPS-44 BR-03); empty until the first sign-in.
    email: Mapped[str | None] = mapped_column(String(320))
    idp_issuer: Mapped[str | None] = mapped_column(String(255))
    idp_subject: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role, "role"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")

    tenant: Mapped[Tenant] = relationship(lazy="raise")


class UserSession(AuditMixin, Base):
    __tablename__ = "user_session"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    user_account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user_account.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The Identity Provider session and its tokens, encrypted (SAPS-44 BR-04, BR-05, BR-07).
    idp_session_id: Mapped[str | None] = mapped_column(String(255), index=True)
    refresh_token_encrypted: Mapped[str | None] = mapped_column(Text)
    id_token_encrypted: Mapped[str | None] = mapped_column(Text)
    access_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[UserAccount] = relationship(lazy="raise")


class MatchingSettings(AuditMixin, Base):
    """One row per tenant (DEC-015); defaults 0.5 USD and 300 USD."""

    __tablename__ = "matching_settings"

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), primary_key=True)
    price_tolerance_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), server_default="0.5")
    approval_threshold_usd: Mapped[Decimal] = mapped_column(Numeric(18, 2), server_default="300")


class InboundMail(AuditMixin, Base):
    """A mail read from a company mailbox and what became of it (SAPS-45 BR-05)."""

    __tablename__ = "inbound_mail"
    __table_args__ = (
        UniqueConstraint("tenant_id", "mail_key", name="uq_inbound_mail_tenant_id_mail_key"),
        Index("ix_inbound_mail_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    mailbox_address: Mapped[str] = mapped_column(String(320))
    mail_key: Mapped[str] = mapped_column(String(500))
    sender: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(String(500))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[InboundMailStatus] = mapped_column(
        _enum(InboundMailStatus, "inbound_mail_status"), server_default=InboundMailStatus.RECEIVED.value
    )
    skip_reason: Mapped[str | None] = mapped_column(String(50))
    attachments: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProcessingCalendarRule(AuditMixin, Base):
    """One rule of a company's processing calendar (SAPS-52 BR-01); `position` keeps the manager's order."""

    __tablename__ = "processing_calendar_rule"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[RuleKind] = mapped_column(_enum(RuleKind, "rule_kind"))
    from_day: Mapped[int | None] = mapped_column(Integer)
    to_day: Mapped[int | None] = mapped_column(Integer)
    weekday: Mapped[int | None] = mapped_column(Integer)
    day: Mapped[date | None] = mapped_column(Date)
    label: Mapped[str | None] = mapped_column(String(100))


class Invoice(AuditMixin, Base):
    """An uploaded vendor invoice and its processing state (data model §4.1)."""

    __tablename__ = "invoice"
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_invoice_tenant_id_idempotency_key"),
        Index("ix_invoice_duplicate_check", "tenant_id", "vendor_code", "invoice_number_normalized"),
        # The invoice list and search of SAPS-46 (migration 0010).
        Index("ix_invoice_tenant_created", "tenant_id", "created_at", "id"),
        Index("ix_invoice_tenant_invoice_date", "tenant_id", "invoice_date"),
        Index("ix_invoice_tenant_total_amount", "tenant_id", "total_amount"),
        # The release of held invoices, oldest first (SAPS-52, migration 0011).
        Index("ix_invoice_tenant_status_created", "tenant_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    status: Mapped[InvoiceStatus] = mapped_column(_enum(InvoiceStatus, "invoice_status"))
    invoice_type: Mapped[InvoiceType | None] = mapped_column(_enum(InvoiceType, "invoice_type"))
    vendor_code: Mapped[str | None] = mapped_column(String(20))
    vendor_name: Mapped[str | None] = mapped_column(String(200))
    invoice_number: Mapped[str | None] = mapped_column(String(50))
    invoice_number_normalized: Mapped[str | None] = mapped_column(String(50))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3), server_default="USD")
    subtotal_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    tax_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    price_tolerance_applied: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    approval_threshold_applied: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    requires_approval: Mapped[bool | None] = mapped_column(Boolean)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("user_account.id"))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("user_account.id"))
    channel: Mapped[IntakeChannel] = mapped_column(
        _enum(IntakeChannel, "intake_channel"), server_default=IntakeChannel.UPLOAD.value
    )
    inbound_mail_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("inbound_mail.id"))
    # Set when an Accounting Manager lets the invoice through a closed period; never held again (SAPS-52).
    released_from_hold_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erp_document_number: Mapped[str | None] = mapped_column(String(50))  # SAPS-49: set when Posted
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posting_held_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # DEC-070
    approval_reasons: Mapped[list[str] | None] = mapped_column(
        JSONB
    )  # why it waits for the manager (DEC-075)
    # SAPS-55 (DEC-079): the route copied when the invoice entered approval (null = default route) and
    # the level waiting for a decision (null when the invoice does not wait).
    approval_route: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    approval_level: Mapped[int | None] = mapped_column(SmallInteger)
    file_name: Mapped[str] = mapped_column(String(255))
    file_content_type: Mapped[str] = mapped_column(String(100))
    file_size_bytes: Mapped[int] = mapped_column(BigInteger)
    file_sha256: Mapped[str] = mapped_column(String(64))
    file_storage_key: Mapped[str] = mapped_column(String(500))
    idempotency_key: Mapped[str] = mapped_column(String(64))
    rejected_reason: Mapped[str | None] = mapped_column(String(1000))

    lines: Mapped[list[InvoiceLine]] = relationship(
        back_populates="invoice", lazy="raise", order_by="InvoiceLine.line_number"
    )
    exceptions: Mapped[list[InvoiceException]] = relationship(back_populates="invoice", lazy="raise")


class InvoiceLine(AuditMixin, Base):
    """One line of an invoice and its matching result."""

    __tablename__ = "invoice_line"
    __table_args__ = (
        UniqueConstraint("invoice_id", "line_number", name="uq_invoice_line_invoice_id_line_number"),
        Index("ix_invoice_line_po_line", "tenant_id", "po_number", "po_line_number"),  # SAPS-19 BR-10
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice.id"))
    line_number: Mapped[int] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(String(500))
    po_number: Mapped[str | None] = mapped_column(
        String(20)
    )  # as on the invoice; matching validates it (EX3)
    po_line_number: Mapped[int | None] = mapped_column(Integer)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    line_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    match_status: Mapped[MatchStatus] = mapped_column(
        _enum(MatchStatus, "match_status"), server_default=MatchStatus.NOT_MATCHED.value
    )
    po_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    expected_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    do_number: Mapped[str | None] = mapped_column(String(50))  # as on the invoice (SAPS-51)
    matched_do_number: Mapped[str | None] = mapped_column(String(50))  # received lot of the last run
    pir_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    gl_account: Mapped[str | None] = mapped_column(String(20))  # non-PO invoices (SAPS-50, DEC-074)
    cost_center: Mapped[str | None] = mapped_column(String(20))

    invoice: Mapped[Invoice] = relationship(back_populates="lines", lazy="raise")


class InvoiceException(AuditMixin, Base):
    """An exception raised for an invoice; at most one open per code and line (data model §4.1)."""

    __tablename__ = "invoice_exception"
    __table_args__ = (
        Index(
            "uq_invoice_exception_open",
            "invoice_id",
            "code",
            "invoice_line_id",
            unique=True,
            postgresql_where=text("status = 'OPEN'"),
            postgresql_nulls_not_distinct=True,  # header-level exceptions have no line
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice.id"), index=True)
    invoice_line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoice_line.id"))
    code: Mapped[ExceptionCode] = mapped_column(_enum(ExceptionCode, "exception_code"))
    message: Mapped[str] = mapped_column(String(1000))
    accepted_fingerprint: Mapped[str | None] = mapped_column(
        String(64)
    )  # values it was accepted on (SAPS-49 BR-05)
    status: Mapped[ExceptionStatus] = mapped_column(
        _enum(ExceptionStatus, "exception_status"), server_default=ExceptionStatus.OPEN.value
    )
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("user_account.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    invoice: Mapped[Invoice] = relationship(back_populates="exceptions", lazy="raise")


class ApprovalRoute(AuditMixin, Base):
    """The approval route of one invoice type of a company (SAPS-55 BR-01); its levels are approver rows."""

    __tablename__ = "approval_route"

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), primary_key=True)
    invoice_type: Mapped[InvoiceType] = mapped_column(_enum(InvoiceType, "invoice_type"), primary_key=True)


class ApprovalRouteApprover(AuditMixin, Base):
    """One named approver of one level of a route (SAPS-55 BR-02); a person at most once per route."""

    __tablename__ = "approval_route_approver"
    __table_args__ = (
        UniqueConstraint("tenant_id", "invoice_type", "user_id", name="uq_approval_route_approver_user"),
        ForeignKeyConstraint(
            ["tenant_id", "invoice_type"],
            ["approval_route.tenant_id", "approval_route.invoice_type"],
            name="fk_approval_route_approver_route",
            ondelete="CASCADE",
        ),
        CheckConstraint("level_number BETWEEN 1 AND 5", name="ck_approval_route_approver_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    invoice_type: Mapped[InvoiceType] = mapped_column(_enum(InvoiceType, "invoice_type"))
    level_number: Mapped[int] = mapped_column(SmallInteger)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user_account.id"))


class Approval(AuditMixin, Base):
    """A decision on one level of an invoice's approval route (SAPS-22, SAPS-55; insert only)."""

    __tablename__ = "approval"
    __table_args__ = (UniqueConstraint("invoice_id", "level", name="uq_approval_invoice_level"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice.id"), index=True)
    decided_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("user_account.id"))
    decision: Mapped[ApprovalDecision] = mapped_column(_enum(ApprovalDecision, "approval_decision"))
    comment: Mapped[str | None] = mapped_column(String(1000))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    level: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    as_fallback: Mapped[bool] = mapped_column(Boolean, server_default="false")  # DEC-078


class InvoiceEvent(AuditMixin, Base):
    """Audit trail of status changes and user actions on an invoice (insert only)."""

    __tablename__ = "invoice_event"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice.id"), index=True)
    status_from: Mapped[InvoiceStatus | None] = mapped_column(_enum(InvoiceStatus, "invoice_status"))
    status_to: Mapped[InvoiceStatus] = mapped_column(_enum(InvoiceStatus, "invoice_status"))
    action: Mapped[str] = mapped_column(String(50))
    actor: Mapped[str] = mapped_column(String(100))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notification(AuditMixin, Base):
    """An in-app notification for one user (DEC-021); one row per recipient."""

    __tablename__ = "notification"
    __table_args__ = (Index("ix_notification_recipient_unread", "recipient_id", "read_at", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenant.id"), index=True)
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user_account.id"))
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice.id"), index=True)
    type: Mapped[NotificationType] = mapped_column(_enum(NotificationType, "notification_type"))
    message: Mapped[str] = mapped_column(String(500))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
