import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.text import has_visible_content
from app.schemas.attachment import AttachmentRead
from app.schemas.user import UserSummary


class ReactionRead(BaseModel):
    """One emoji and everyone who chose it.

    The count and "did I react" both come from this list on the client. Keeping
    them out of the wire format is what lets the same shape serve both history
    and the live broadcast, which reaches every member in one frame and so cannot
    carry a per-reader flag.
    """

    emoji: str
    user_ids: list[uuid.UUID]


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chat_id: uuid.UUID
    sender_id: uuid.UUID
    source_lang: str
    original_text: str
    style: str
    reply_to_id: uuid.UUID | None = None
    created_at: datetime
    translated_text: str | None = None
    translation_pending: bool = False
    deleted_at: datetime | None = None
    edited_at: datetime | None = None
    reactions: list[ReactionRead] = []
    attachment: AttachmentRead | None = None
    """The file on this message, if it carries one.

    Not loaded from the ORM object — `Attachment` deliberately has no relationship to
    `Message` (an async lazy load raises), and one query per bubble is exactly what a
    page of twenty photos must not cost. The caller fills it from a single lookup for
    the whole page; the default is what a message without a file already is.
    """


class EditMessageRequest(BaseModel):
    """Same limits as sending, because it produces the same thing: a message body.

    Validated here rather than in the service, so a 4001-character edit is refused
    at the boundary and never reaches the translation queue.

    Empty is allowed at this boundary and refused deeper down, which is the same shape
    as sending: a caption typed by mistake can be taken off a photo, but the last word
    of a text message cannot be taken off the message. Only the service knows which of
    the two this is, because only the service knows whether a file is attached.
    """

    text: str = Field(default="", max_length=4000)

    @field_validator("text")
    @classmethod
    def _trim(cls, value: str) -> str:
        trimmed = value.strip()
        return trimmed if has_visible_content(trimmed) else ""


class TranslationReportRequest(BaseModel):
    """"This translation is wrong", with an optional word on what is wrong with it.

    Nothing else travels: the texts and the language pair are looked up on the server
    from the message and the reader's own language, so the only thing the report can
    put in front of a linguist is this comment.

    Blank reads as no comment. A report with nothing written on it is still worth
    having — it says which language pair went wrong, which is most of the signal.
    """

    comment: str | None = Field(default=None, max_length=500)

    @field_validator("comment")
    @classmethod
    def _trim(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed if has_visible_content(trimmed) else None


class ChatEventRead(BaseModel):
    """A system line in the conversation: someone changed reading language, or the
    membership of a group changed. Rendered by the client as a centred pill,
    ordered among messages by time.

    Names travel with the event rather than being looked up by the client: the
    person a line is about may have left the group, and then the client has no
    way to turn their id into a name.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chat_id: uuid.UUID
    actor_id: uuid.UUID
    actor_name: str = ""
    target_id: uuid.UUID | None = None
    target_name: str | None = None
    kind: str
    lang: str | None = None
    title: str | None = None
    created_at: datetime


class MessagePage(BaseModel):
    """A page of history, plus everyone who wrote any of it.

    `senders` is not the chat's membership and is not a substitute for it: it is
    only there so a name can be put on a message whose author is no longer a
    member. The client prefers the live participant list and falls back to this,
    which is why someone removed from a group keeps their name on what they said
    instead of turning into "deleted user". Sent once per page rather than per
    message — the same few people write most of a page.
    """

    messages: list[MessageRead]
    events: list[ChatEventRead] = []
    senders: list[UserSummary] = []
    next_cursor: str | None
    prev_cursor: str | None = None


class MessageHit(BaseModel):
    """One search result. `text` is what this reader sees — their own words, or the
    translation into their language. The chat's name and avatar are deliberately not
    here: the client already holds the chat list and resolves them from it."""

    message_id: uuid.UUID
    chat_id: uuid.UUID
    sender_id: uuid.UUID
    text: str
    created_at: datetime


class SearchResults(BaseModel):
    messages: list[MessageHit]
    truncated: bool = False




class TranslationPreviewRequest(BaseModel):
    """A draft, as typed so far. The same ceiling as a message: a preview of text
    that could not be sent would cost a translation nobody will ever read."""

    text: str = Field(max_length=4000)


class TranslationPreviewRead(BaseModel):
    """Both null when there is nothing to preview: a group, a partner who reads the
    draft as written, or translation switched off. The client then hides the strip."""

    target_lang: str | None = None
    translated_text: str | None = None
