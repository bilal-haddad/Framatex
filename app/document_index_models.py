"""Durable jobs and source passages for the document index."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, REAL, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from .core import Base


class DocumentIndexJob(Base):
    __tablename__ = "document_index_jobs"

    version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True)
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    lease: Mapped[str | None] = mapped_column(String(32))
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    status: Mapped[str] = mapped_column(String(24), server_default="pending")
    analysis: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))

    __table_args__ = (Index("ix_document_index_jobs_available", "available_at"),)


class DocumentPassage(Base):
    __tablename__ = "document_passages"

    version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    content: Mapped[str] = mapped_column(Text)
    location: Mapped[dict] = mapped_column(JSON)
    embedding: Mapped[list[float] | None] = mapped_column(JSON(none_as_null=True).with_variant(ARRAY(REAL), "postgresql"))
    embedding_model: Mapped[str | None] = mapped_column(String(160))
