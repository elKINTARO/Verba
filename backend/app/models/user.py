import datetime as dt
import uuid

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, SmallInteger, String, func, text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "gender IN ('male', 'female', 'unspecified')", name="ck_users_gender"
        ),
        CheckConstraint(
            "avatar_preset BETWEEN 1 AND 14", name="ck_users_avatar_preset"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, index=True, nullable=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    reading_language: Mapped[str] = mapped_column(String(8), nullable=False)
    understood_languages: Mapped[list[str]] = mapped_column(
        ARRAY(String(8)), nullable=False, server_default=text("'{}'")
    )
    """Languages this person reads without help, besides `reading_language`. A message
    in one of them is not translated for them unless they press "Translate". Never
    contains `reading_language` itself; empty means nothing extra, as before."""
    realtime_translation_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    gender: Mapped[str | None] = mapped_column(String(16), nullable=True)
    """Only for translation: "I'm tired" becomes "fatigué" or "fatiguée" by it.

    Four states, not three. NULL means nobody asked yet, and the app shows the
    question; "unspecified" is an answer — the person chose not to say — and the app
    never asks again. Folding the two together would either nag people who declined
    or never reach the ones who registered before the question existed.
    """
    avatar_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    avatar_preset: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    """One of the drawings the app ships (1..14, as many as constants/avatarPresets.ts lists), or None for initials.

    A number rather than an image: the pictures live in the app, so choosing one
    uploads nothing and costs no storage, and a new set ships with a build."""
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    banned_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """Set by an administrator acting on a report. A banned account cannot sign in and
    every token it holds is refused. Not the allow-list's "take away access": with
    sign-up open there is no list, and a removed number simply signs up again."""
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
