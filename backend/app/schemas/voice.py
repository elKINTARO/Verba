from pydantic import BaseModel, ConfigDict


class VoiceTextRead(BaseModel):
    """Where recognising this recording stands, for the person who pressed.

    The words are here when there are any, because a press on a recording that has
    already been recognised should show them at once and not wait for a frame that was
    sent before this person pressed. `failure` is the same short code the row carries.
    """

    model_config = ConfigDict(from_attributes=True)

    status: str
    language: str | None = None
    text: str | None = None
    failure: str | None = None
