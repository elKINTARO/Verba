import asyncio
import datetime as dt
import difflib
import logging
import re
import time
import uuid
from dataclasses import dataclass, replace

import sentry_sdk
from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.text import has_visible_content
from app.models import Chat, ChatMember, Message, MessageDeletion, MessageTranslation, User
from app.services.translation import cache, metrics, router
from app.services.translation.base import (
    TranslationProvider,
    TranslationRequest,
    TranslationResult,
)
from app.services.translation.detect import detect_language
from app.services.translation.spoken import voice_text

CONTEXT_MESSAGES = 5
_RETRY_DELAY_SECONDS = 2

_in_flight = asyncio.Semaphore(settings.translation_max_in_flight)

logger = logging.getLogger(__name__)


@dataclass
class DeliveryPlan:
    message_id: uuid.UUID
    chat_id: uuid.UUID
    sender_id: uuid.UUID
    source_lang: str
    target_lang: str
    translated_text: str | None
    recipient_ids: list[uuid.UUID]
    edited_at: dt.datetime | None = None
    fresh: bool = True
    """Whether this run is the first to translate the message into this language.

    A run happens again whenever somebody presses "Translate", whenever the message is
    edited, and when a dead worker's job is taken back; each recomputes every language
    that has readers. The frame is idempotent, so it goes out again. A push is not — it
    would tell people who have long since read the message about it a second time — so
    it goes out only for a language this run is the first to have.

    `edited_at` is the message's, as it was when the translation began: a push composed
    from the old text must not be sent for a message that has changed since.
    """

    def frame(self) -> dict:
        payload = {
            "message_id": str(self.message_id),
            "chat_id": str(self.chat_id),
            "source_lang": self.source_lang,
            "target_lang": self.target_lang,
        }
        if self.translated_text is None:
            return {"type": "message.translation_failed", "payload": payload}
        return {
            "type": "message.translated",
            "payload": {**payload, "translated_text": self.translated_text},
        }


READS_TRANSLATIONS = and_(
    User.realtime_translation_enabled.is_(True), ChatMember.realtime_translation_enabled.is_(True)
)
"""A reader who is shown translations: their own switch and this chat's both on.

Anyone else is not translated for at all — the switch used to hide the translation
and still pay for it, which is where the money went in chats that looked free.
Needs `User` joined to `ChatMember`, as every query that uses it has.
"""


def reads_in_original(source_lang: str) -> ColumnElement[bool]:
    """A reader for whom a message in `source_lang` needs no translation: it is their
    reading language, or one they said they understand.

    The one definition of that rule. The translation worker and the socket (who gets
    the push at once, because nothing is coming) both ask it here; written twice, a
    change to one would leave "translating…" under a message that is never translated.
    Needs `User`, like `READS_TRANSLATIONS`.
    """
    return or_(User.reading_language == source_lang, User.understood_languages.any(source_lang))


async def translate_message(
    session: AsyncSession,
    message_id: uuid.UUID,
    provider: TranslationProvider,
    asked_by: frozenset[uuid.UUID] = frozenset(),
) -> list[DeliveryPlan]:
    """Translate for every reader who reads in another language and wants it, and still
    has the message: hidden for someone — by them, or by their block — is not paid for.

    `asked_by` is who pressed "Translate" under this message. They get it even with
    their switch off, and even when the message is in a language they said they
    understand: that press is the one way to see a translation then, and leaving them
    out would leave the button spinning forever. Not when it is in their reading
    language: there is nothing to translate it into.

    A recording is translated only for those who asked, never for readers who merely have
    translation switched on: its words exist because somebody pressed, and the language
    of everybody else is not money anyone chose to spend. It is never pushed either.
    """
    message = await session.get(Message, message_id)
    if message is None:
        return []
    if message.deleted_at is not None:
        return []
    spoken = await voice_text(session, message)
    text = message.original_text if spoken is None else spoken
    if not text:
        return []

    rows = (
        await session.execute(
            select(
                User.id,
                User.reading_language,
                User.gender,
                READS_TRANSLATIONS,
                reads_in_original(message.source_lang),
            )
            .join(ChatMember, ChatMember.user_id == User.id)
            .where(
                ChatMember.chat_id == message.chat_id,
                User.id != message.sender_id,
                User.id.not_in(
                    select(MessageDeletion.user_id).where(MessageDeletion.message_id == message.id)
                ),
            )
        )
    ).all()

    already = set(
        await session.scalars(
            select(MessageTranslation.target_lang).where(MessageTranslation.message_id == message_id)
        )
    )
    by_lang: dict[str, list[uuid.UUID]] = {}
    for user_id, reading_language, _, reads_translations, reads_original in rows:
        if reading_language == message.source_lang:
            continue
        if user_id not in asked_by and (
            spoken is not None or reads_original or not reads_translations
        ):
            continue
        by_lang.setdefault(reading_language, []).append(user_id)
    if not by_lang:
        return []
    if spoken is not None:
        for user_id, reading_language, _, reads_translations, reads_original in rows:
            group = by_lang.get(reading_language)
            if (
                group is not None
                and user_id not in group
                and reads_translations
                and not reads_original
            ):
                group.append(user_id)

    sender_gender, chat_type = (
        await session.execute(
            select(User.gender, Chat.type)
            .select_from(Message)
            .join(User, User.id == Message.sender_id)
            .join(Chat, Chat.id == Message.chat_id)
            .where(Message.id == message.id)
        )
    ).one()
    recipient_gender = rows[0].gender if chat_type == "direct" and len(rows) == 1 else None

    recent = await _recent_context(session, message)

    requests = [
        build_request(
            text=text,
            source_lang=message.source_lang,
            target_lang=target_lang,
            style=message.style,
            context=await _context_for(session, recent, message, target_lang),
            sender_gender=sender_gender,
            recipient_gender=recipient_gender,
        )
        for target_lang in by_lang
    ]
    outcomes = await asyncio.gather(
        *(_fetch_one(provider, req, message_id) for req in requests)
    )

    # FOR NO KEY UPDATE: keeps a deletion out (it rewrites the row) without waiting on the
    # key-share locks that rows pointing at the message hold until their own commit.
    still_there = await session.scalar(
        select(Message.id)
        .where(Message.id == message_id, Message.deleted_at.is_(None))
        .with_for_update(key_share=True)
    )
    if still_there is None:
        return []

    plans: list[DeliveryPlan] = []
    for (target_lang, recipient_ids), req, (result, elapsed_ms) in zip(
        by_lang.items(), requests, outcomes
    ):
        translated_text = None
        if result is not None:
            try:
                await _persist(session, message_id, target_lang, result)
                translated_text = result.text
            except Exception:
                logger.exception("storing translation failed for %s -> %s", message_id, target_lang)
                sentry_sdk.capture_exception()
                result = None
        metrics.record(target_lang, req.tier, result, elapsed_ms)
        plans.append(
            DeliveryPlan(
                message_id=message_id,
                chat_id=message.chat_id,
                sender_id=message.sender_id,
                source_lang=message.source_lang,
                target_lang=target_lang,
                translated_text=translated_text,
                recipient_ids=recipient_ids,
                edited_at=message.edited_at,
                fresh=target_lang not in already and spoken is None,
            )
        )
    return plans


def build_request(
    *,
    text: str,
    source_lang: str,
    target_lang: str,
    style: str,
    context: list[str],
    sender_gender: str | None,
    recipient_gender: str | None,
) -> TranslationRequest:
    """The request a message is translated with — the chat's and the AI testers' alike.

    One place builds it so the testers cannot drift from what people are shown: the
    router picks the tier here, and a gender the model must not hear is dropped here.
    `context` is the lines before this one made by `context_line`, oldest first, at most
    CONTEXT_MESSAGES.
    """
    return TranslationRequest(
        text=text,
        source_lang=source_lang,
        target_lang=target_lang,
        style=style,
        context=context,
        tier=router.choose_tier(text, style),
        sender_gender=_known_gender(sender_gender),
        recipient_gender=_known_gender(recipient_gender),
    )


async def translate_request(
    provider: TranslationProvider, req: TranslationRequest, *, use_cache: bool = True
) -> TranslationResult:
    """Translate one request the way the chat does: cache, provider, checks, retry.

    Raises when the provider fails twice; the caller decides what a failure means.
    `use_cache=False` is for the AI testers: a re-run after a prompt change must reach
    the model, not be answered from Redis with what the old prompt produced.
    """
    if use_cache:
        cached = await cache.lookup(req)
        if cached is not None:
            return cached
    result, trustworthy = await _translate_checked(provider, req)
    if use_cache and trustworthy:
        await cache.store(req, result)
    return result


def _known_gender(gender: str | None) -> str | None:
    """"male" or "female" pass; "unspecified" and never-asked both mean the model is
    told nothing, which is exactly what it was told before the field existed."""
    return gender if gender in ("male", "female") else None


async def _fetch_one(
    provider: TranslationProvider, req: TranslationRequest, message_id: uuid.UUID
) -> tuple[TranslationResult | None, float]:
    """One language's translation, and how long it took. Touches no session.

    Failures come back as None rather than raising: one language going wrong must
    not cost the others their result, which is what a bare gather would do.
    """
    started = time.monotonic()
    try:
        async with _in_flight:
            result = await translate_request(provider, req)
    except Exception:
        logger.exception("translation failed for message %s -> %s", message_id, req.target_lang)
        sentry_sdk.capture_exception()
        result = None
    return result, (time.monotonic() - started) * 1000


async def _is_target_language(text: str, req: TranslationRequest) -> bool:
    """Cheap sanity check that the provider answered in the language we asked for.

    The failure this catches is the model replying *about* the request instead of
    translating it ("I'm ready to translate. Please provide the message…"). That
    reply is in English while the target is not, so language detection separates
    the two cleanly — measured 0 false positives on 12 real translations across
    all eight languages, and 4/4 meta-replies caught.

    `detect_language` returns the fallback when it cannot decide, so short or
    ambiguous output passes. That is the safe direction: never reject a real
    translation to catch a rare bad one.

    Blind spot, stated plainly: a meta-reply is English, so this cannot see one
    when English *is* the target. The prompt is the defence there.

    Ukrainian and Russian are one case, not two. They share an alphabet and much of a
    vocabulary, and lingua reads short Russian carrying Ukrainian words ("Борщ с
    пампушками", a slogan quoted in Russian spelling) as Ukrainian with high
    confidence. Taking that at its word rejected a correct Russian translation twice
    and handed the reader the Ukrainian original. So between the two, an answer that
    differs from the source is accepted; one that is the source again is still not a
    translation. English chatter is not Cyrillic and is caught as before.
    """
    detected = await detect_language(text, fallback=req.target_lang)
    if detected == req.target_lang:
        return True
    if {detected, req.target_lang} == _SHARED_ALPHABET:
        return _normalized(text) != _normalized(req.text)
    return False


_SHARED_ALPHABET = {"uk", "ru"}


def _normalized(text: str) -> str:
    return " ".join(text.casefold().split())


_FENCE_ECHO_RE = re.compile(
    r"={3,}\s*(?:TRANSLATE_THIS|CONTEXT_ONLY)_[0-9a-f]{16}\s*={3,}", re.IGNORECASE
)


def _strip_fence_echo(result: TranslationResult) -> TranslationResult:
    stripped = _FENCE_ECHO_RE.sub("", result.text).strip()
    if stripped == result.text:
        return result
    logger.warning("provider echoed a prompt fence into the translation; stripped")
    return replace(result, text=stripped)


_META_REPLY_RE = re.compile(
    r"^(?:i['’]m sorry|i apologize|sorry,)"
    r"|\bi(?:['’]m| am)? (?:unable to|can(?:no|['’])t) (?:assist|help|translate|comply)"
    r"|\bplease provide (?:the|a|your) (?:text|message)"
    r"|\b(?:i['’]d|i would) be happy to (?:help|translate|assist)"
    r"|\bas an ai\b",
    re.IGNORECASE,
)


def _cacheable_output(req: TranslationRequest, result: TranslationResult) -> bool:
    if req.target_lang != "en" or not _META_REPLY_RE.search(result.text):
        return True
    logger.warning("target-en output matches a meta-reply shape; delivering it uncached")
    return False


_AFTERTHOUGHT_RE = re.compile(
    r"^\W*(?:(?:wait|hold on|correction|corrected|note|actually|sorry|oops|stop|version"
    r"|alternative|стоп|постойте|прошу прощения|зачекай|зачекайте|вибач"
    r"|attends|attendez|remarque|désolé|espera|corrección|nota|perdón"
    r"|warte|moment|korrektur|hinweis|anmerkung|entschuldigung|aspetta|correzione|scusa"
    r"|czekaj|poprawka|uwaga|przepraszam|wacht|correctie|opmerking"
    r"|bekle|düzeltme|not:|özür|stai|corectare|notă|scuze"
    r"|انتظر|تصحيح|ملاحظة|عذر)(?!\w)"
    r"|подожд|исправ|поправ|примеч|извин|виправ|примітк|уточнен|коригу)",
    re.IGNORECASE,
)

_MOJIBAKE_RE = re.compile(r"[ÂĂÃ][\u00a1-\u00bf\u0100-\u017f]")


def _is_mojibake(text: str) -> bool:
    """UTF-8 bytes shown as other letters: "ÂĄHola, QuĂ© bueno" for "¡Hola, Qué bueno".

    The model produced it once in 477 Russian bot lines, into Spanish. It is not one
    codec read wrong, so it cannot be repaired — only noticed, and asked again.
    Language detection reads it as Spanish, which is why it needs its own check.
    """
    return len(_MOJIBAKE_RE.findall(text)) >= 2


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def _afterthought_start(text: str, source: str) -> int | None:
    """Index of the first paragraph the model added after finishing: a note or a redo.

    A message translates to as many paragraphs as it had. Past that, a paragraph that
    opens like a correction ("Wait, I must correct…", "Стоп, виправляю"), or one that
    repeats an earlier paragraph with small changes, is the model talking to itself —
    seen in the uk bot run of 2026-10-08, where readers got two or three versions and
    an English note. Language detection cannot see it: most of the text is the target.
    """
    paragraphs, count = _paragraphs(text), len(_paragraphs(source))
    for index in range(count, len(paragraphs)):
        extra = paragraphs[index]
        if _AFTERTHOUGHT_RE.match(extra) or any(
            difflib.SequenceMatcher(None, extra, earlier).ratio() > 0.6
            for earlier in paragraphs[:index]
        ):
            return index
    return None


_TRANSLATION_WORD = (
    r"переклад|перевод|translation|traduction|übersetzung|traducción|traduzione"
    r"|tłumaczenie|vertaling|çeviri|traducere|ترجمة"
)
_INLINE_CORRECTION_RE = re.compile(
    rf"[—–,-]\s*(?:ні|нет|no|nein|non|nee|hayır|nu|لا)\b[,.]?\s*(?:{_TRANSLATION_WORD})\s*:",
    re.IGNORECASE,
)


def _inline_correction(text: str, source: str) -> re.Match[str] | None:
    """A model that corrects itself inside one line: "Так, дякую largely — ні, переклад: …".

    Seen once on the cheap tier (Dutch bot run, 2026-10-19), where no second paragraph
    exists for `_afterthought_start` to find. What follows the marker is the clean
    translation. A source that itself says "no, translation:" is left alone.
    """
    if _INLINE_CORRECTION_RE.search(source):
        return None
    return _INLINE_CORRECTION_RE.search(text)


def _without_afterthought(text: str, source: str) -> str:
    if match := _inline_correction(text, source):
        text = text[match.end() :].strip()
    index = _afterthought_start(text, source)
    return text if index is None else "\n\n".join(_paragraphs(text)[:index])


_MIXED_SCRIPT_RE = re.compile(r"(?=\w*[\u0400-\u04ff])(?=\w*[A-Za-z\u00c0-\u024f])\w+")
_CYRILLIC_TARGETS = {"uk", "ru"}


def _mixes_scripts(text: str, req: TranslationRequest) -> bool:
    """A Cyrillic word with a Latin letter inside it: "smażеної", "Мирoцкое", "дpositивний".

    The model writes a lookalike letter (e, o, p) or a Polish one into a Cyrillic word.
    7 lines in the bot runs from 2026-10-08 to 10-19, and the prompt rule against it
    did not stop it. A source that has such a word itself is left alone.
    """
    return (
        req.target_lang in _CYRILLIC_TARGETS
        and _MIXED_SCRIPT_RE.search(text) is not None
        and _MIXED_SCRIPT_RE.search(req.text) is None
    )


async def _acceptable(result: TranslationResult, req: TranslationRequest) -> bool:
    return (
        bool(result.text)
        and _afterthought_start(result.text, req.text) is None
        and _inline_correction(result.text, req.text) is None
        and not _is_mojibake(result.text)
        and not _mixes_scripts(result.text, req)
        and await _is_target_language(result.text, req)
    )


async def _translate_checked(
    provider: TranslationProvider, req: TranslationRequest
) -> tuple[TranslationResult, bool]:
    """Translate, then verify it looks like a translation. Returns (result, cacheable)."""
    result = await _translate_with_retry(provider, req)
    if result.provider == "mock":
        return result, True
    result = _strip_fence_echo(result)
    if await _acceptable(result, req):
        return result, _cacheable_output(req, result)

    logger.warning(
        "provider answered %s->%s in the wrong language; retrying once",
        req.source_lang,
        req.target_lang,
    )
    result = _strip_fence_echo(await provider.translate(req))
    if await _acceptable(result, req):
        return result, _cacheable_output(req, result)

    trimmed = _without_afterthought(result.text, req.text)
    if trimmed != result.text and await _is_target_language(trimmed, req):
        logger.warning("provider added a note or a second version twice; delivering the first part")
        return replace(result, text=trimmed), False

    if (
        result.text
        and _afterthought_start(result.text, req.text) is None
        and _inline_correction(result.text, req.text) is None
        and not _is_mojibake(result.text)
        and await _is_target_language(result.text, req)
    ):
        logger.warning("provider mixed alphabets inside a word twice; delivering it as it is")
        return result, False

    logger.error(
        "provider will not translate %s->%s; delivering the original untranslated",
        req.source_lang,
        req.target_lang,
    )
    sentry_sdk.capture_message("translation provider returned non-target-language output")
    return replace(result, text=req.text), False


async def _translate_with_retry(provider: TranslationProvider, req: TranslationRequest):
    try:
        return await provider.translate(req)
    except Exception:
        logger.warning(
            "provider call failed for %s->%s, retrying once in %ss",
            req.source_lang,
            req.target_lang,
            _RETRY_DELAY_SECONDS,
        )
        await asyncio.sleep(_RETRY_DELAY_SECONDS)
        return await provider.translate(req)


def context_line(*, mine: bool, original: str, as_read: str | None = None) -> str:
    """One earlier message as the model sees it: who wrote it, and for the author's own,
    what the reader was shown for it.

    Every message is translated on its own, so a man who was "Pan" in the last line
    became "Lei" in the next, and a woman who said "zauważyłam" was written down as
    "prosiłbym" (Polish bot run, 2026-10-09). Seeing its own earlier translation of the
    same author lets the model keep the form of address and the gender it already chose.
    """
    if not mine:
        return f"Other person: {original}"
    if not as_read:
        return f"Author: {original}"
    return f"Author: {original}\nAuthor, as the reader was shown it: {as_read}"


async def _recent_context(
    session: AsyncSession, message: Message
) -> list[tuple[uuid.UUID, uuid.UUID | None, str]]:
    """The last few messages from this chat, oldest first: (id, sender, original).

    Context and the message reach the model in ONE call — never split "understand
    the context" from "translate", quality drops at the handoff.
    """
    rows = await session.execute(
        select(Message.id, Message.sender_id, Message.original_text)
        .where(
            Message.chat_id == message.chat_id,
            Message.created_at < message.created_at,
            Message.deleted_at.is_(None),
        )
        .order_by(Message.created_at.desc())
        .limit(CONTEXT_MESSAGES)
    )
    return [
        (row.id, row.sender_id, row.original_text)
        for row in list(rows)[::-1]
        if has_visible_content(row.original_text)
    ]


async def _context_for(
    session: AsyncSession,
    recent: list[tuple[uuid.UUID, uuid.UUID | None, str]],
    message: Message,
    target_lang: str,
) -> list[str]:
    """`recent` as one reader's language saw it: the author's lines carry their translation."""
    mine = [id_ for id_, sender_id, _ in recent if sender_id == message.sender_id]
    shown: dict[uuid.UUID, str] = {}
    if mine:
        rows = await session.execute(
            select(MessageTranslation.message_id, MessageTranslation.translated_text).where(
                MessageTranslation.message_id.in_(mine),
                MessageTranslation.target_lang == target_lang,
            )
        )
        shown = {message_id: text for message_id, text in rows}
    return [
        context_line(
            mine=sender_id == message.sender_id, original=text, as_read=shown.get(id_)
        )
        for id_, sender_id, text in recent
    ]


async def _persist(session: AsyncSession, message_id, target_lang, result) -> None:
    stmt = pg_insert(MessageTranslation).values(
        message_id=message_id,
        target_lang=target_lang,
        translated_text=result.text,
        provider=result.provider,
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        cached=result.cached,
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_message_translations_msg_lang",
        set_={
            "translated_text": stmt.excluded.translated_text,
            "provider": stmt.excluded.provider,
            "model": stmt.excluded.model,
            "input_tokens": stmt.excluded.input_tokens,
            "output_tokens": stmt.excluded.output_tokens,
            "cached": stmt.excluded.cached,
        },
    )
    await session.execute(stmt)
