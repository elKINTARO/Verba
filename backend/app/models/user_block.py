import datetime as dt
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UserBlock(Base):
    """One person refusing to hear from another, in a direct chat or a new group.

    One-way and silent: the blocked person is never told. Nothing here is shown to
    them, which is why the row carries no reason and no flag of its own on either
    account — what blocking does is decided in the services that read this table.

    The block holds the number as well as the account. Deleting an account used to
    take its blocks with it, so whoever was blocked could delete theirs, sign up again
    with the same number and write to you as if nothing had happened. Now the account
    link goes NULL, the number stays, and signing up with that number takes the block
    over (`blocks.follow_number`). Kept only while the block stands, and never shown
    to anyone. The blocker's own deletion still ends their blocks.

    The number is kept as a keyed hash (`blocks.number_hash`), not as the number: it is
    only ever compared for equality, and someone who deleted their account is owed that
    their phone number goes with it. A hash of a phone number without a key could be
    reversed by trying every number; with the key, a copy of this table cannot.
    """

    __tablename__ = "user_blocks"
    __table_args__ = (
        UniqueConstraint("blocker_id", "blocked_id", name="uq_user_blocks_pair"),
        CheckConstraint("blocker_id <> blocked_id", name="ck_user_blocks_not_self"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    blocker_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    blocked_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    blocked_phone_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
