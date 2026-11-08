import datetime as dt
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ChatEvent(Base):
    """A system line in a conversation — something happened that is not a message.

    Deliberately NOT a row in `messages`: an event is not authored content. It has
    no translation, never counts toward unread, and never becomes the chat-list
    preview — folding it into messages would mean teaching every one of those
    queries to skip it. The client renders it as a centred pill, like a date.

    Kinds: `reading_language_changed` carries `lang`; `member_added` /
    `member_removed` / `member_left` carry a `target_id`; `group_renamed` carries
    the new `title`. Three payload columns for five kinds, each nullable for the
    kinds that do not use it. A JSON blob would be shorter to write and impossible
    to query.
    """

    __tablename__ = "chat_events"
    __table_args__ = (Index("ix_chat_events_chat_created", "chat_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    chat_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chats.id", ondelete="CASCADE"), nullable=False
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    lang: Mapped[str | None] = mapped_column(String(8), nullable=True)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
