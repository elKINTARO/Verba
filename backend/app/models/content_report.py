import datetime as dt
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

REASONS = ("spam", "harassment", "threat", "hate", "sexual", "other")
STATUSES = ("open", "dismissed", "removed", "banned")


class ContentReport(Base):
    """One reader saying a message is abusive, for an administrator to act on.

    `snapshot` holds the message and the five before it as the reporter saw them,
    with their own translation beside each original: the author can edit or delete
    afterwards, and the administrator may not read the source language. So the links
    to the message, chat and author are SET NULL rather than CASCADE — the report is
    the evidence and outlives what it is about. One report per reader per message;
    reporting again replaces the reason and comment.
    """

    __tablename__ = "content_reports"
    __table_args__ = (
        UniqueConstraint("message_id", "reporter_id", name="uq_content_reports_one_per_person"),
        CheckConstraint(f"reason IN {REASONS}", name="ck_content_reports_reason"),
        CheckConstraint(f"status IN {STATUSES}", name="ck_content_reports_status"),
        Index("ix_content_reports_queue", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    chat_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("chats.id", ondelete="SET NULL"), index=True, nullable=True
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reported_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'open'"))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
