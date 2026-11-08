import uuid

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.reactions import Emoji
from app.core.text import has_visible_content


class SendMessagePayload(BaseModel):
    """Text, a file, or both — never neither.

    `text` stopped being required the moment a photo could be sent on its own: a
    picture with no caption is an ordinary message, not a malformed one. What used to
    be an error is now a value — blank text normalises to `""` instead of being
    refused, because empty is a legitimate state when something else travels with it.

    Which moves the emptiness check from the field to the model, where it can see both
    halves. Losing it entirely is the thing to avoid: a frame with no text and no file
    would become an empty bubble, a push notification with nothing in it, and a paid
    translation call for a string with nothing to translate.
    """

    chat_id: uuid.UUID
    text: str = Field(default="", max_length=4000)
    client_msg_id: str = Field(min_length=1, max_length=64)
    reply_to_id: uuid.UUID | None = None
    attachment_id: uuid.UUID | None = None

    @field_validator("text")
    @classmethod
    def _trim(cls, value: str) -> str:
        trimmed = value.strip()
        return trimmed if has_visible_content(trimmed) else ""

    @model_validator(mode="after")
    def _needs_something_to_send(self) -> "SendMessagePayload":
        if not self.text and self.attachment_id is None:
            raise ValueError("a message must carry text or an attachment")
        return self


class TypingPayload(BaseModel):
    chat_id: uuid.UUID


class ReactionPayload(BaseModel):
    """`emoji: null` takes your reaction off — the same frame both ways, because
    tapping the one you already chose is how you remove it.

    Typed as the fixed set rather than a string: reaction emoji are rendered in
    everyone else's chat, so anything outside the six is rejected here at the
    boundary instead of reaching the database.
    """

    message_id: uuid.UUID
    emoji: Emoji | None = None
