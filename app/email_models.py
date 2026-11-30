"""Messagerie sortante persistante et file transactionnelle PostgreSQL."""
from __future__ import annotations

from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .core import Base, utcnow
from .models import uid


class OutgoingEmail(Base):
    __tablename__ = "outgoing_emails"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_outgoing_email_idempotency"),
        Index("ix_outgoing_email_queue", "status", "next_attempt_at", "created_at"),
        Index("ix_outgoing_email_history", "created_at", "status", "origin"),
        Index("ix_outgoing_email_launch", "launch_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    idempotency_key: Mapped[str] = mapped_column(String(180))
    status: Mapped[str] = mapped_column(String(32), default="draft")
    origin: Mapped[str] = mapped_column(String(20), default="manual")
    mode: Mapped[str] = mapped_column(String(20), default="simulation")
    provider: Mapped[str] = mapped_column(String(30), default="smtp")
    event_key: Mapped[str | None] = mapped_column(String(220), nullable=True, index=True)
    from_address: Mapped[str] = mapped_column(String(254))
    from_name: Mapped[str] = mapped_column(String(160), default="FRAMATEX")
    to_json: Mapped[str] = mapped_column(Text, default="[]")
    cc_json: Mapped[str] = mapped_column(Text, default="[]")
    bcc_json: Mapped[str] = mapped_column(Text, default="[]")
    recipient_count: Mapped[int] = mapped_column(Integer, default=1)
    subject: Mapped[str] = mapped_column(String(300))
    text_body: Mapped[str] = mapped_column(Text)
    html_body: Mapped[str] = mapped_column(Text)
    signature: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    recipient_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    client_id: Mapped[str | None] = mapped_column(ForeignKey("client_accounts.id"), nullable=True, index=True)
    launch_id: Mapped[str | None] = mapped_column(ForeignKey("launches.id"), nullable=True)
    template_id: Mapped[str | None] = mapped_column(ForeignKey("email_templates.key"), nullable=True)
    automation_rule_id: Mapped[str | None] = mapped_column(ForeignKey("email_automation_rules.event_name"), nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    locked_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    smtp_message_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    accepted_recipients_json: Mapped[str] = mapped_column(Text, default="[]")
    rejected_recipients_json: Mapped[str] = mapped_column(Text, default="{}")
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OutgoingEmailAttachment(Base):
    __tablename__ = "outgoing_email_attachments"
    __table_args__ = (UniqueConstraint("email_id", "document_version_id", name="uq_email_attachment_version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email_id: Mapped[str] = mapped_column(ForeignKey("outgoing_emails.id", ondelete="CASCADE"), index=True)
    document_version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id"))
    filename: Mapped[str] = mapped_column(String(250))
    content_type: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))


class EmailTemplate(Base):
    __tablename__ = "email_templates"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    subject_template: Mapped[str] = mapped_column(String(300))
    text_template: Mapped[str] = mapped_column(Text)
    html_template: Mapped[str] = mapped_column(Text)
    allowed_variables_json: Mapped[str] = mapped_column(Text, default="[]")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class EmailAutomationRule(Base):
    __tablename__ = "email_automation_rules"
    event_name: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    recipient_kind: Mapped[str] = mapped_column(String(40))
    template_key: Mapped[str] = mapped_column(ForeignKey("email_templates.key"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class EmailDeliveryAttempt(Base):
    __tablename__ = "email_delivery_attempts"
    __table_args__ = (Index("ix_email_attempt_message", "email_id", "started_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email_id: Mapped[str] = mapped_column(ForeignKey("outgoing_emails.id", ondelete="CASCADE"))
    worker_id: Mapped[str] = mapped_column(String(80))
    attempt_number: Mapped[int] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(40))
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmailSystemState(Base):
    __tablename__ = "email_system_state"
    id: Mapped[str] = mapped_column(String(20), primary_key=True, default="global")
    suspended: Mapped[bool] = mapped_column(Boolean, default=False)
    suspension_reason: Mapped[str] = mapped_column(Text, default="")
    worker_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    worker_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_smtp_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_smtp_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
