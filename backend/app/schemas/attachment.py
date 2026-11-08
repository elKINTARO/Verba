import uuid

from pydantic import BaseModel, ConfigDict

from app.schemas.voice import VoiceTextRead


class DocumentTranslationRead(BaseModel):
    """Where this file's translation into the caller's language has got to.

    The answer to pressing the button, and it has to say `status` rather than just
    "accepted" — the same file in the same language may already be translated because
    somebody else in the chat reads that language too. A client told only "accepted"
    would show "translating…" and wait for a socket frame that has already been and
    gone.

    Nothing about cost or model here. Those are on the row because the usage screen
    adds them up; a reader has no use for them and every field handed out is a field
    that has to keep being true.
    """

    model_config = ConfigDict(from_attributes=True)

    status: str
    target_lang: str

    file_name: str | None = None
    content_type: str | None = None
    """What the translated file is called and what it is, once there is one.

    Both empty until then, and both needed the moment there is: a phone saving a file
    names it from here, and hands it to whichever app opens that type. Without them the
    client would have to guess, and it would guess wrong on a PDF — those come back as
    Word documents (decision Р3), so neither the extension nor the type survives.

    Nothing new is revealed. The name is the name of a file this reader can already
    open, with the language written into it.
    """

    failure: str | None = None
    """On a `failed` row, the file's own reason: `document_too_large` or
    `document_unreadable`. Empty when the fault was ours and another press may work.

    The same codes those refusals carry as HTTP errors, rather than a second vocabulary
    for the same two facts.
    """


class AttachmentRead(BaseModel):
    """What the client is told about a file.

    No `storage_key`. It is the one field that says where the bytes actually live,
    and the client has no use for it: everything it can do with a file goes through
    an id and an endpoint that checks who is asking.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    file_name: str
    content_type: str
    size_bytes: int
    width: int | None = None
    height: int | None = None
    duration_ms: int | None = None

    translation: DocumentTranslationRead | None = None
    """This file in the reading language of whoever is asking, or nothing.

    Whoever is asking, and nobody else: the same document in a group of five
    languages has up to five of these, and each person's screen is about theirs. A
    payload carrying all of them would be answering a question nobody asked and
    telling everyone what everyone else reads.

    `None` covers three different things on purpose — never ordered, cannot be
    translated at all, not sent yet — because the client does the same thing with all
    three: it offers the button, and the answer to pressing it is the endpoint's job.
    """

    transcript: VoiceTextRead | None = None
    """The words of a recording, for a reader who is not its speaker, or nothing.

    Nothing for the speaker (they know what they said and the button is not drawn for
    them), for anything that is not a recording, and for a recording nobody has asked the
    words of. The same fields a press answers with, so a screen reads one shape whether
    it came from the history, the press or a frame.
    """
