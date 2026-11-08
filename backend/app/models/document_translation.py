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


class DocumentTranslation(Base):
    """One attempt to translate one uploaded file into one language.

    A table of its own rather than more columns on `attachments`, because a file has
    one row there and may be translated into as many languages as there are people
    reading it. `attachments.message_id` is unique — one file per message — so there
    is nowhere on that row for a second, third and fourth version to live.

    **The unique pair is the lock.** Translating a document is the one action in this
    app where a single press costs real money, and two people pressing the button at
    the same second is not a rare accident, it is what happens when a contract lands
    in a group chat. So a row is written *before* the model is called, in status
    `pending`, and the database refuses the second one. The loser of that race does
    not pay; it waits for the same file. Doing this check in Python would mean reading
    and then writing, and everything between those two statements is where the second
    press fits.

    **A retry must UPDATE this row, never insert another.** The lock that stops the
    second press is the same lock that stops a second *attempt*, and it does not know
    the difference. A worker killed halfway leaves a `pending` row behind; if the code
    that picks the work up again tries to insert, the database refuses, and that file
    can never be translated into that language for as long as the row exists. Whatever
    reclaims abandoned work — see the queue — has to reach this row and reset it, or
    the failure mode of a crash is permanent rather than temporary.

    The artefact columns are empty until there is an artefact. A `pending` row knows
    which file and which language and nothing else; `storage_key`, `file_name`,
    `content_type` and `size_bytes` are filled in when the translated file has been
    stored, and stay empty forever on a row that ends `failed`. `storage_key` is
    unique for the same reason it is on `attachments`, and nullable for the same
    reason `message_id` is there: Postgres allows any number of NULLs in a unique
    column, so the constraint binds the finished rows and leaves the rest alone.

    The token counts are the whole bill for the attempt, including calls whose answers
    were discarded for coming back the wrong shape. They are what the cost screen adds
    to the message translations, so a `failed` row still carries the money it burned.
    """

    __tablename__ = "document_translations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'done', 'failed')", name="ck_document_translations_status"
        ),
        UniqueConstraint(
            "attachment_id", "target_lang", name="uq_document_translations_attachment_lang"
        ),
        UniqueConstraint("storage_key", name="uq_document_translations_storage_key"),
        Index("ix_document_translations_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("attachments.id", ondelete="SET NULL"), nullable=True
    )
    """The file this translates — or nothing, once that file has been deleted.

    Not a cascade, because this row is also the bill. The daily budget and the usage
    screen add up what these rows cost, and a cascade took the cost away with the file:
    order a translation, wait for it, delete the message, and the money was spent but
    no longer counted — ten times an hour, past a ceiling that could not see it. So the
    row outlives the file as a record of what it cost, and `attachments.keys_to_erase`
    empties everything on it that described the file (where the bytes were, what they
    were called) in the same transaction that deletes the file.
    """
    target_lang: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    failure: Mapped[str | None] = mapped_column(String(32), nullable=True)
    """Why a `failed` row failed, when the reason is the file's rather than ours.

    The error code of the refusal — `document_too_large` or `document_unreadable` —
    and empty for everything else: a provider that was down, a queue that gave up, a
    worker that died. Those two are the only failures where pressing the button again
    will fail again the same way, and the only ones where the person has something
    different to do about it, so they are the only ones worth remembering. The reader
    learns about a failure long after the press answered `pending`, from a frame or
    from the next page load, so the reason has to outlive the worker that found it.
    """

    storage_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)

    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
