import datetime as dt
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Attachment(Base):
    """A file someone uploaded, and the message it ended up on.

    `message_id` is nullable because the file exists before the message does: the
    client uploads first and sends afterwards. A row with no message is either in
    flight or abandoned, and only its age tells the two apart.

    That column is unique rather than merely indexed, which is how "one file per
    message" stops being a convention and becomes a fact: Postgres allows any number
    of NULLs in a unique column, so the constraint binds attached rows and leaves the
    unattached ones alone.

    No relationship to `Message` on purpose. Async SQLAlchemy raises on a lazy load,
    so anything that walked one would have to be eager-loaded anyway, and history
    fetches a page of attachments in one query rather than one per message.
    """

    __tablename__ = "attachments"
    __table_args__ = (
        CheckConstraint("kind IN ('image', 'file', 'audio')", name="ck_attachments_kind"),
        CheckConstraint(
            "kind <> 'audio' OR duration_ms IS NOT NULL", name="ck_attachments_audio_has_length"
        ),
        UniqueConstraint("message_id", name="uq_attachments_message"),
        UniqueConstraint("storage_key", name="uq_attachments_storage_key"),
        Index(
            "ix_attachments_orphans",
            "created_at",
            postgresql_where=text("message_id IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(200), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
