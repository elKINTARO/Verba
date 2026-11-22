import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.core.text import has_visible_content
from app.schemas.attachment import AttachmentRead
from app.schemas.user import UserSummary

StylePreference = Literal["auto", "business", "casual", "blunt", "gentle"]


def _stripped(value: object) -> object:
    if not isinstance(value, str):
        return value
    return value.strip() if has_visible_content(value) else ""


GroupTitle = Annotated[str, BeforeValidator(_stripped), Field(min_length=1, max_length=200)]


class OpenChatRequest(BaseModel):
    user_id: uuid.UUID


class CreateGroupRequest(BaseModel):
    title: GroupTitle
    user_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class AddMembersRequest(BaseModel):
    user_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class GroupTitleUpdate(BaseModel):
    title: GroupTitle


class StylePreferenceUpdate(BaseModel):
    style_preference: StylePreference


class ChatTranslationUpdate(BaseModel):
    realtime_translation_enabled: bool


class ChatPinUpdate(BaseModel):
    pinned: bool


class ChatArchiveUpdate(BaseModel):
    archived: bool


class LastMessage(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sender_id: uuid.UUID
    original_text: str
    source_lang: str | None = None
    """The language it was written in, so the list can tag a translated preview
    with where it came from (FR, JA) the way the chat does under each message."""
    created_at: datetime
    deleted_at: datetime | None = None
    attachment: AttachmentRead | None = None
    """What the chat list shows when the last message is a photo with no caption.

    Without it the row is blank: the text is empty by design and nothing else here
    says a file was sent, so the client has no way to draw "📷 Photo" — it cannot
    distinguish a picture from a message that somehow lost its text.

    The whole `AttachmentRead` rather than a flag, because the two cases need different
    words: an image is "📷 Photo" in the reader's language, a document is "📎" and its
    own name, which is the same in every language.
    """
    translated_text: str | None = None
    """The last message in the reader's language, when a translation exists yet.

    The list is the first screen anyone sees, and it showed the sender's language:
    a Ukrainian reader got French previews and met the translation only inside the
    chat. None while the translation is on its way, when the message was already in
    the reader's language, and after an edit until the new text is translated — the
    client shows the original in every one of those cases.
    """


class ChatRead(BaseModel):
    id: uuid.UUID
    type: str
    title: str | None
    participants: list[UserSummary]
    last_message: LastMessage | None
    unread_count: int
    style_preference: StylePreference
    realtime_translation_enabled: bool = True
    others_read_at: datetime | None = None
    pinned: bool = False
    archived: bool = False
    blocked_by_me: bool = False
    """A direct chat whose other person I blocked: the app shows "Unblock" instead of
    the composer. Never true on the blocked person's side — a block is silent."""
    created_at: datetime