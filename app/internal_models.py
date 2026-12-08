"""Informations de pilotage et collaboration strictement internes."""
from __future__ import annotations

from datetime import date, datetime
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, false, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column
from .core import Base, utcnow
from .models import uid


class LaunchOperations(Base):
    __tablename__ = "launch_operations"
    launch_id: Mapped[str] = mapped_column(ForeignKey("launches.id"), primary_key=True)
    article: Mapped[str | None] = mapped_column(String(180), nullable=True)
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provisional_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    definitive_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    responsible_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    # Fiche commande complète (0016_order_sheet) : toutes les valeurs restent facultatives ;
    # NULL signifie « non renseigné », jamais zéro. Les références sont du texte (zéros initiaux).
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    workshop: Mapped[str | None] = mapped_column(String(150), nullable=True, index=True)
    color: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    of_number: Mapped[str | None] = mapped_column(String(60), nullable=True, index=True)
    quantity_launched: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantity_delivered: Mapped[int | None] = mapped_column(Integer, nullable=True)
    invoice_ref: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    desired_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    client_order_ref: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    client_account_id: Mapped[str | None] = mapped_column(ForeignKey("client_accounts.id"), nullable=True, index=True)


class AutonomousOrderPassport(Base):
    """Latest explicitly selected offline QR for a launch; never a bearer credential."""
    __tablename__ = "autonomous_order_passports"
    launch_id: Mapped[str] = mapped_column(ForeignKey("launches.id", ondelete="CASCADE"), primary_key=True)
    fields_json: Mapped[str] = mapped_column(Text)
    payload: Mapped[str] = mapped_column(Text)
    png: Mapped[bytes] = mapped_column(LargeBinary)
    data_fingerprint: Mapped[str] = mapped_column(String(64))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    generated_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class InternalComment(Base):
    __tablename__ = "internal_document_comments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    document_version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ExperienceNote(Base):
    __tablename__ = "internal_experience_notes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    launch_id: Mapped[str | None] = mapped_column(ForeignKey("launches.id"), index=True, nullable=True)
    # Les retours créés par un collaborateur sont toujours rattachés à l'un des
    # quatre sous-dossiers. NULL reste réservé aux anciennes données non
    # classées et aux notes générales du chef.
    folder_slug: Mapped[str | None] = mapped_column(String(12), index=True, nullable=True)
    partner_id: Mapped[str | None] = mapped_column(ForeignKey("business_partners.id"), index=True, nullable=True)
    party_type: Mapped[str] = mapped_column(String(20), index=True)
    party_name: Mapped[str] = mapped_column(String(150), index=True)
    category: Mapped[str] = mapped_column(String(30))
    body: Mapped[str] = mapped_column(Text)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    importance: Mapped[str] = mapped_column(String(20), default="information", server_default="information")
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    recommendation: Mapped[str | None] = mapped_column(Text, nullable=True)
    validation_status: Mapped[str] = mapped_column(String(12), default="pending", server_default="pending")
    preventive_alert_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    evidence_version_id: Mapped[str | None] = mapped_column(ForeignKey("document_versions.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class BusinessPartner(Base):
    __tablename__ = "business_partners"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    party_type: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str] = mapped_column(String(180))
    normalized_name: Mapped[str] = mapped_column(String(180), index=True)
    business_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    client_account_id: Mapped[str | None] = mapped_column(ForeignKey("client_accounts.id"), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_activity: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PartnerAlias(Base):
    __tablename__ = "business_partner_aliases"
    __table_args__ = (UniqueConstraint("partner_id", "normalized_name"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    partner_id: Mapped[str] = mapped_column(ForeignKey("business_partners.id"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    normalized_name: Mapped[str] = mapped_column(String(180), index=True)


class LaunchPartner(Base):
    __tablename__ = "launch_partners"
    __table_args__ = (UniqueConstraint("launch_id", "partner_id"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    launch_id: Mapped[str] = mapped_column(ForeignKey("launches.id"), index=True)
    partner_id: Mapped[str] = mapped_column(ForeignKey("business_partners.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ExperienceDecision(Base):
    __tablename__ = "internal_experience_decisions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    note_id: Mapped[str] = mapped_column(ForeignKey("internal_experience_notes.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
