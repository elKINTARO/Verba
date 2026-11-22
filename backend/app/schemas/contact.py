import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.user import DisplayName


class ContactPerson(BaseModel):
    """A person as the address book shows them.

    `phone` is here because you had to know almost all of it to reach this row, or
    because you already added them. It is never part of a plain listing of accounts.
    `alias` is the owner's private name for them; `display_name` stays what they call
    themselves, so the client can show both on the contact card.
    """

    id: uuid.UUID
    display_name: str
    alias: str | None = None
    phone: str | None = None
    reading_language: str
    avatar_url: str | None = None
    avatar_preset: int | None = None
    is_contact: bool = False


class ContactList(BaseModel):
    contacts: list[ContactPerson]


class PhoneSearch(BaseModel):
    """The number travels in the body, which is why this endpoint is a POST for what
    is really a read. A query string lands verbatim in every access log — uvicorn's own
    and the platform's proxy in front of it — and those logs outlive the database and
    fall outside any deletion request. Same reasoning as `AllowedPhoneRemove` and the
    push token in `DeviceUnregister`."""

    phone: str = Field(max_length=32)


class PhoneSearchResults(BaseModel):
    people: list[ContactPerson]


class ContactCreate(BaseModel):
    user_id: uuid.UUID
    phone: str | None = Field(default=None, max_length=32)


class ContactRename(BaseModel):
    alias: DisplayName | None = Field(default=None)


class ContactRead(BaseModel):
    contact: ContactPerson
    created_at: datetime
