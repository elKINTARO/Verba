import datetime as dt
import uuid
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _blank_is_nothing(value: object) -> object:
    """A note of spaces is no note. Left as "" it would count as a value and overwrite
    the real note when a number is re-added to fix its spelling."""
    if not isinstance(value, str):
        return value
    return value.strip() or None


Note = Annotated[Annotated[str, Field(max_length=120)] | None, BeforeValidator(_blank_is_nothing)]


class AdminUserRow(BaseModel):
    """One line of the people list: a number, an account, or a number and its account.

    Almost everything is optional because two different things produce a row. A
    number invited but never used has no account, so no name and no language. An
    account whose access was revoked has no `note` and no place on the list. Even
    `phone` can be missing: `users.phone` is nullable, so an account with no number
    at all produces a row with nothing on either side.
    """

    model_config = ConfigDict(from_attributes=True)

    phone: str | None
    note: str | None
    has_access: bool
    has_account: bool
    user_id: uuid.UUID | None
    display_name: str | None
    reading_language: str | None
    is_admin: bool
    since: dt.datetime | None


class AllowedPhoneCreate(BaseModel):
    """Adding a number. The note is who it belongs to — "Іван, бухгалтерія" — and it
    is the only thing that makes a screen of numbers readable a year later."""

    phone: str = Field(min_length=5, max_length=20)
    note: Note = None


class AllowedPhoneRemove(BaseModel):
    """Taking a number off the list.

    The number travels in the body of the DELETE, not in its path. A path lands
    verbatim in every access log — uvicorn's own and the platform's proxy in front of
    it — and those logs outlive the database and fall outside any deletion request.
    A phone number is personal data; it does not belong in a line kept for a year to
    debug a 500. Same reasoning as the push token in `DeviceUnregister`.
    """

    phone: str = Field(min_length=5, max_length=20)


class UsageModelRow(BaseModel):
    """One model's share of the window. `cost_usd` is `None`, never 0, when nobody has
    given this model a price — see `translation/pricing.py`."""

    model: str
    translations: int
    cached: int
    input_tokens: int
    output_tokens: int
    cost_usd: float | None


class UsageDay(BaseModel):
    day: dt.date
    translations: int
    cost_usd: float


class UsageSummary(BaseModel):
    """An estimate, and named one everywhere it is shown. The only source of truth
    about money is the provider's own console; this is what our own rows imply."""

    days: int
    since: dt.date
    translations: int

    documents: int = 0
    """How many of those translations were whole documents rather than messages.

    Shown separately because they are not the same size of thing. A message is a
    fraction of a cent; a fifty-page contract is most of a dollar, per language. A
    total that folds them together answers "how much did we spend" and hides "on
    what", which is the only question this screen is opened to settle.
    """

    voice_recordings: int = 0
    voice_seconds: int = 0
    voice_cost_usd: float = 0.0
    unpriced_voice: int = 0
    """Speech recognition, kept apart for the same reason as `documents`: it is paid by
    the minute and not by the token, so folding it into the translation counts would
    make both numbers mean something else. Its cost is inside `cost_usd` and each day's,
    because those answer "how much did we spend". Recordings on a model nobody priced
    are counted in `unpriced_voice` and add nothing to the cost."""

    cached: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    saved_usd: float
    unpriced_translations: int
    models: list[UsageModelRow]
    daily: list[UsageDay]


class TranslationReportRow(BaseModel):
    """One complaint about a translation, as the linguists see it.

    Deliberately anonymous. Who wrote the message, who complained, which chat it was
    and what was said around it are all absent: the people in a private conversation
    did not agree to have it read by whoever holds the admin account, and none of it
    is needed to judge whether a translation is wrong. The language pair, the style
    and the two texts are the whole of the evidence.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_lang: str
    target_lang: str
    style: str
    original_text: str
    translated_text: str
    comment: str | None
    created_at: dt.datetime
    reviewed_at: dt.datetime | None


class AdminAppointment(BaseModel):
    phone: str = Field(min_length=5, max_length=20)


class AdminFlagUpdate(BaseModel):
    """Appoint (`true`) or dismiss (`false`). Not a toggle: two administrators acting
    on the same person from two screens would otherwise undo each other's decision
    and neither would know which way it landed."""

    is_admin: bool
