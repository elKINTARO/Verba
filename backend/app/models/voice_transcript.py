import datetime as dt
import uuid

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class VoiceTranscript(Base):
    """What was said in one voice message: one row per recording, for everybody.

    The words belong to the message and not to a reader, so there is one row however
    many people press "Show text" — the first press pays and the rest read it. That
    makes the unique `attachment_id` the lock, as `uq_document_translations_attachment_lang`
    is for documents: the row is written `pending` before the provider is called, and
    the database refuses the second one, so two presses in the same second cost once.

    **A retry must UPDATE this row, never insert another.** The lock does not tell a
    second press from a second attempt, so a worker killed halfway leaves a `pending`
    row that whatever reclaims the work has to reach and reset, or that recording could
    never be recognised again.

    `empty` is a real answer: nobody said anything, or nothing that could be made out.
    It is not `failed` — the provider answered and was paid for.

    The link to the file is `SET NULL`, not `CASCADE`, because this row is also the bill.
    The daily ceiling and the usage screen add up `audio_ms`, and a cascade would take
    the cost away with the file, so deleting a message would hand back the day's
    budget. What was said is cleared separately when the message goes (`text`,
    `language`), because that is personal data and the cost is not.

    There is no link to the message, on purpose: the message is `attachments.message_id`
    and is reached through the file. A second `SET NULL` link to `messages` made the
    database fail deleting a message — it clears one link, and updating the row for it
    re-checks the other against a file the same statement has just removed.
    """

    __tablename__ = "voice_transcripts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'done', 'empty', 'failed')",
            name="ck_voice_transcripts_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("attachments.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    status: Mapped[str] = mapped_column(String(8), nullable=False, server_default=text("'pending'"))
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure: Mapped[str | None] = mapped_column(String(40), nullable=True)
    model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    audio_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
