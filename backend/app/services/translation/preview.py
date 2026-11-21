"""What the other person will read, shown while the message is still being typed.

The preview is built from exactly the request the message will be translated with
once it is sent: the same source language detection, style, context lines and genders.
The translation cache is keyed on that request, so when the message goes out its
translation is answered from Redis and the preview has not been paid for twice.
"""

import datetime as dt
import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.text import has_visible_content
from app.models import ChatMember, Message, User
from app.services import chat as chat_service
from app.services.translation import service
from app.services.translation.base import TranslationProvider
from app.services.translation.detect import detect_language
from app.services.translation.factory import create_provider

logger = logging.getLogger(__name__)


_provider: TranslationProvider | None = None
_provider_failed = False


def preview_provider() -> TranslationProvider | None:
    """The API process's own provider, built on first use. The translation workers
    build theirs in another process; this one only ever answers previews. None when
    it cannot be built, and previews then stay empty instead of failing every call."""
    global _provider, _provider_failed
    if _provider is None and not _provider_failed:
        try:
            _provider = create_provider()
        except Exception:
            _provider_failed = True
            logger.exception("translation previews are off: the provider could not be created")
    return _provider


@dataclass
class Preview:
    target_lang: str
    translated_text: str


async def preview(
    session: AsyncSession,
    provider: TranslationProvider,
    sender: User,
    chat_id: uuid.UUID,
    text: str,
) -> Preview | None:
    """The partner's translation of `text`, or None when they would read it as written.

    None, rather than an error, for everything that is not a failure: a group (there is
    no one reader to preview for), a partner who reads this language or understands it,
    one who has translation switched off, or text with nothing to translate. The client
    hides the strip then. Membership is checked first, so a stranger learns nothing.
    """
    member = await chat_service._ensure_member(session, chat_id, sender.id)
    if not has_visible_content(text):
        return None
    partner_id = await chat_service.direct_partner(session, chat_id, sender.id)
    if partner_id is None:
        return None

    partner = (
        await session.execute(
            select(
                User.reading_language,
                User.gender,
                service.READS_TRANSLATIONS,
                User.understood_languages,
            )
            .join(ChatMember, ChatMember.user_id == User.id)
            .where(ChatMember.chat_id == chat_id, User.id == partner_id)
        )
    ).one_or_none()
    if partner is None:
        return None
    reading_language, partner_gender, reads_translations, understood = partner

    source_lang = await detect_language(
        text, sender.reading_language, sender.understood_languages or ()
    )
    if not reads_translations:
        return None
    if reading_language == source_lang or source_lang in (understood or []):
        return None

    # A message that is not stored: _recent_context reads the chat as of now, which
    # is what it will read for the real message the moment it is sent.
    draft = Message(
        chat_id=chat_id,
        sender_id=sender.id,
        source_lang=source_lang,
        original_text=text,
        created_at=dt.datetime.now(dt.timezone.utc),
    )
    recent = await service._recent_context(session, draft)
    req = service.build_request(
        text=text,
        source_lang=source_lang,
        target_lang=reading_language,
        style=member.style_preference,
        context=await service._context_for(session, recent, draft, reading_language),
        sender_gender=sender.gender,
        recipient_gender=partner_gender,
    )
    result = await service.translate_request(provider, req)
    return Preview(target_lang=reading_language, translated_text=result.text)
