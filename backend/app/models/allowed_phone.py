import datetime as dt
import uuid

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AllowedPhone(Base):
    """One row = one number that may sign in. Membership IS the access.

    There is no "disabled" flag anywhere: a person is cut off by deleting their row,
    so two fields can never disagree about who is allowed in. The `users` row keeps
    its own life — profile, messages, contacts — and says nothing about access.

    The number is the primary key and is stored already normalized. Storing what the admin typed would let
    "+380 67 123 45 67" and "+380671234567" sit here as two different people.
    """

    __tablename__ = "allowed_phones"

    phone: Mapped[str] = mapped_column(String(20), primary_key=True)
    note: Mapped[str | None] = mapped_column(String(120), nullable=True)
    added_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
