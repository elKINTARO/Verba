import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.message import TranslationReportRequest


class ContentReportRequest(TranslationReportRequest):
    """"This message is abusive": a reason from the list, and an optional comment.

    The comment has the same limits as a translation report's, and so is inherited.
    Nothing else travels — the message, its translation and what was said before it are
    copied on the server from what this reader can see, so a report cannot be used to
    put chosen words in front of an administrator except in the comment.
    """

    reason: Literal["spam", "harassment", "threat", "hate", "sexual", "other"]


class ReportedLine(BaseModel):
    """One message as the reporter saw it: who wrote it, when, and both texts."""

    sender: str
    sent_at: datetime
    source_lang: str
    original_text: str
    translated_text: str | None = None


class ReportedFile(BaseModel):
    kind: str
    file_name: str


class ContentReportRow(BaseModel):
    """One report as an administrator reads it.

    Names, never numbers: the evidence is what was said and who said it, and a phone
    number adds nothing to judging a message while being the one thing nobody agreed to
    show. `file_available` says whether "Open file" would work now, which the snapshot
    cannot know.
    """

    id: uuid.UUID
    reason: str
    comment: str | None
    status: str
    reporter_name: str
    reported_name: str
    author_banned: bool
    can_unban: bool
    """Only on the report behind the ban that stands now. `author_banned` alone is not
    enough to show the button: the same person can have been banned over several."""
    message: ReportedLine
    context: list[ReportedLine]
    attachment: ReportedFile | None
    file_available: bool
    created_at: datetime
    reviewed_at: datetime | None


class FileLink(BaseModel):
    url: str
