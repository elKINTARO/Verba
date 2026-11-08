import datetime as dt
import uuid

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MessageTranslationAsk(Base):
    """One row = this reader pressed "Translate" under this message.

    A translation is stored once per target language, so it is there for everyone who
    reads that language, whether or not they asked. A reader who understands the
    message's own language is shown it only when they asked: their press is the one
    thing that makes the translation theirs, and it has to survive a reload.
    """

    __tablename__ = "message_translation_asks"
    __table_args__ = (
        UniqueConstraint("message_id", "user_id", name="uq_message_translation_asks_msg_user"),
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
