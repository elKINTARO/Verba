import datetime as dt
import uuid

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, func, select, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.message import Message


class MessageDeletion(Base):
    """One row = one user hid one message from their own history ("delete for me").

    Deleting for EVERYONE is not recorded here — that tombstones the message
    itself (see Message.deleted_at) so every participant sees it disappear.
    """

    __tablename__ = "message_deletions"
    __table_args__ = (
        UniqueConstraint("message_id", "user_id", name="uq_message_deletions_msg_user"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


def hidden_for(user_id: uuid.UUID):
    """Correlated EXISTS: this user deleted the message for themselves.

    Used everywhere a user is shown messages — history, the chat-list preview and
    the unread badge — and everywhere they are handed a message's file, so a hidden
    message cannot reappear in one of them. Lives beside the model it reads so that
    `services.attachments` can use it without importing `services.chat`, which
    imports it.
    """
    return (
        select(MessageDeletion.id)
        .where(MessageDeletion.message_id == Message.id, MessageDeletion.user_id == user_id)
        .exists()
    )
