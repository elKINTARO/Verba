import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, computed_field

from app.core.config import settings

from app.core.text import has_visible_content

ReadingLanguage = Literal["uk", "fr", "en", "es", "de", "pl", "ru", "it", "nl", "tr", "ro", "ar"]

Gender = Literal["male", "female", "unspecified"]


def _stripped(value: object) -> object:
    if not isinstance(value, str):
        return value
    return value.strip() if has_visible_content(value) else ""


DisplayName = Annotated[str, BeforeValidator(_stripped), Field(min_length=1, max_length=120)]


# How many drawings the app ships. The database check says the same number.
AVATAR_PRESETS = 14


class UserRead(BaseModel):
    """What I see about myself. `is_admin` lives here and nowhere else — the client
    needs it to decide whether the panel exists at all, and that is the whole use."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    phone: str | None = None
    display_name: str
    reading_language: str
    understood_languages: list[str]
    """Mine only: here and in no other schema. The people I write to are not told
    what I can read without a translation."""
    realtime_translation_enabled: bool
    avatar_url: str | None
    avatar_preset: int | None = None
    is_admin: bool
    gender: str | None = None
    """None means never asked, and the app asks. Here and in no other schema: it is
    for translation, and nobody else has a use for knowing it."""

    @computed_field
    @property
    def manages_people(self) -> bool:
        """Whether the people screen is there for this administrator.

        It is only while sign-up is invite-only; see `get_people_admin` for why. The
        client shows that menu on this flag alone, so switching the gate needs no build.
        """
        return self.is_admin and settings.invite_only

    @computed_field
    @property
    def voice_messages(self) -> bool:
        """Whether this server can take a recording: it needs the file store, as photos do.

        The microphone is drawn on this flag alone, so switching voice off (or a
        deployment with no store) needs no build. A build that predates the microphone
        never reads it, and shows a recording as a file.
        """
        return bool(settings.storage_provider)

    @computed_field
    @property
    def voice_text(self) -> bool:
        """Whether "Show text" can work: speech recognition is configured here."""
        return bool(settings.stt_provider) and bool(settings.storage_provider)


class UserSummary(BaseModel):
    """What everyone else sees about me — in chat lists, participants and senders.

    No `is_admin`. Who administers the company is not a fact the rest of the company
    has any use for, and a field on every participant of every chat is the widest
    possible way to publish it. Hiding a menu is not a permission anyway: the lock is
    `get_current_admin`, and it does not consult this.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    reading_language: str
    avatar_url: str | None
    avatar_preset: int | None = None


def _without_repeats(languages: list[str]) -> list[str]:
    return list(dict.fromkeys(languages))


class UserUpdate(BaseModel):
    display_name: DisplayName | None = None
    reading_language: ReadingLanguage | None = None
    understood_languages: (
        Annotated[list[ReadingLanguage], Field(max_length=12), AfterValidator(_without_repeats)]
        | None
    ) = None
    realtime_translation_enabled: bool | None = None
    avatar_preset: int | None = Field(default=None, ge=0, le=AVATAR_PRESETS)
    """1..14 picks a drawing; 0 goes back to initials; absent or null leaves it."""
    gender: Gender | None = None
    """Absent or null leaves it as it is. There is no way back to "never asked" from
    here, on purpose: "unspecified" is how someone takes their answer back."""