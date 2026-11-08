"""Where the words of a message are, when they are not in the message.

A voice message has no text of its own: what was said is a row of `voice_transcripts`,
written when somebody pressed "Show text". Translation asks here instead of reading
`original_text`, so a recording is translated from its words, and a recording nobody has
asked the words of is not translated at all.
"""

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Attachment, Message, VoiceTranscript


async def voice_text(session: AsyncSession, message: Message) -> str | None:
    """None for a message that is not a recording; otherwise its words, empty until they
    have been recognised. A caption on a recording is not translated — one message has
    one translation per language, and the words are what the reader asked for."""
    row = (
        await session.execute(
            select(VoiceTranscript.text)
            .select_from(Attachment)
            .outerjoin(
                VoiceTranscript,
                and_(VoiceTranscript.attachment_id == Attachment.id, VoiceTranscript.status == "done"),
            )
            .where(Attachment.message_id == message.id, Attachment.kind == "audio")
        )
    ).first()
    return None if row is None else (row[0] or "")


async def source_text(session: AsyncSession, message: Message) -> str:
    spoken = await voice_text(session, message)
    return message.original_text if spoken is None else spoken
