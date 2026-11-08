import asyncio
import datetime as dt
import logging
import uuid
from pathlib import PurePosixPath
from typing import AsyncIterator, Iterable, Sequence
from urllib.parse import quote, unquote

import sentry_sdk
from sqlalchemy import Row, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.redis import redis_client
from app.core.errors import (
    BadRequestError,
    FileTooLargeError,
    NotFoundError,
    ServiceBusyError,
    UnsupportedFileError,
    VoiceTooLongError,
    VoiceTooShortError,
)
from app.db.session import SessionLocal
from app.models import (
    Attachment,
    ChatMember,
    DocumentTranslation,
    Message,
    User,
    VoiceTranscript,
)
from app.models.message_deletion import hidden_for
from app.services import media
from app.services.storage.base import ObjectStore
from app.services.storage.factory import object_store

logger = logging.getLogger(__name__)

ACCEPTED: dict[str, tuple[str, str]] = {
    "image/jpeg": ("image", ".jpg"),
    "image/png": ("image", ".png"),
    "image/webp": ("image", ".webp"),
    "application/pdf": ("file", ".pdf"),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ("file", ".docx"),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ("file", ".xlsx"),
    "text/plain": ("file", ".txt"),
    "text/csv": ("file", ".csv"),
    "audio/mp4": ("audio", ".m4a"),
    "audio/webm": ("audio", ".webm"),
}

VOICE_MIN_MS = 500
VOICE_MAX_MS = 300_000
VOICE_TOLERANCE_MS = 1_000
_MAX_LENGTH_DIGITS = 9
VOICE_MAX_BYTES = 10 * 1024 * 1024
VOICE_MAX_BYTES_PER_SECOND = 24_000
VOICE_HEADER_SLACK_BYTES = 65_536

_FALLBACK_NAME = "file"
_MAX_NAME = 255


def safe_file_name(raw: str | None) -> str:
    """The name a person sees, with everything that is not a name taken out.

    It arrives percent-encoded because it travels in a header, and headers are
    latin-1: a Ukrainian file name sent raw would either be mangled or rejected by
    the HTTP client before it left the device.

    It never reaches the storage key, so this is not a path-traversal defence — the
    key is built from uuids. It is here because the name is shown in a chat and
    offered as a download filename, and `../../etc/passwd` or a newline in either
    place is somebody else's bug waiting to happen.
    """
    name = PurePosixPath(unquote(raw or "").replace("\\", "/")).name
    name = "".join(character for character in name if character.isprintable()).strip()
    if not name.strip("."):
        return _FALLBACK_NAME
    return name[:_MAX_NAME] or _FALLBACK_NAME


def normalized_type(raw: str | None) -> str:
    """`image/jpeg; charset=binary` and `IMAGE/JPEG` are the same type.

    Normalised once, here, and the normalised value is what gets stored — otherwise
    the column holds whatever spelling the client happened to use, and every later
    comparison has to remember to strip it again.
    """
    return (raw or "").split(";")[0].strip().lower()


_TEXT_BY_EXTENSION = {".csv": "text/csv", ".txt": "text/plain"}


def settled_text_type(content_type: str, file_name: str) -> str:
    """Plain text and CSV are the one pair the bytes cannot separate, so the name does.

    `media.sniff` answers "this is text" to both and `verify` accepts either
    declaration, because no signature tells a CSV from prose. That gap costs nothing
    while the file is only stored, and costs something the moment it is translated:
    the stored type picks the parser, so a spreadsheet uploaded as `text/plain`
    reaches the model as whole lines — `Найменування;Ціна;12` in one piece — rather
    than cell by cell, which is the only reason the CSV parser exists.

    The name is not evidence about the contents and is never used as any. It decides
    between two types the contents already agree with, and nothing else.
    """
    if content_type not in media.TEXT_TYPES:
        return content_type
    return _TEXT_BY_EXTENSION.get(PurePosixPath(file_name).suffix.lower(), content_type)


def classify(content_type: str) -> tuple[str, str]:
    """(kind, extension) for a type we accept, or a refusal.

    An allow-list, deliberately: a deny-list protects against exactly the types
    somebody remembered to write down, which is the same shape of mistake the
    environment check made before the audit.

    In this step the type is the one the client declared. Trusting it is not the
    final answer — but the mapping has to
    exist here anyway, because `kind` is a column and something must fill it.
    """
    accepted = ACCEPTED.get(content_type)
    if accepted is None:
        raise UnsupportedFileError("that kind of file is not accepted")
    return accepted


def declared_length(raw: str | None) -> int | None:
    """Content-Length as a number, or None if it is missing or nonsense."""
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def checked_duration(raw: str | None) -> int:
    """The length a client states for a recording, in milliseconds, or a refusal.

    Stated by the client because the container cannot be trusted to say: a browser's
    WebM carries no duration at all, and reading one out of an MP4 would be a parser
    for a number we can bound another way. Only digits are accepted — `int()` alone
    takes `" 12 "`, `"+5"` and `"1_000"`, and a header is not the place to be liberal.

    Judged before the body is read, so a recording that is too long is refused from
    the headers rather than after minutes of uploading. The same length also bounds
    how much of the body is read (`room_for`), so a size that contradicts it stops
    the reading instead of being found out afterwards.
    """
    if raw is None or not (raw.isascii() and raw.isdigit()):
        raise BadRequestError("a voice recording needs its length, in whole milliseconds")
    if len(raw) > _MAX_LENGTH_DIGITS:
        raise VoiceTooLongError("that recording is too long")
    duration = int(raw)
    if duration < VOICE_MIN_MS:
        raise VoiceTooShortError("that recording is too short")
    if duration > VOICE_MAX_MS + VOICE_TOLERANCE_MS:
        raise VoiceTooLongError("that recording is too long")
    return duration


def room_for(duration_ms: int) -> int:
    """The most bytes a recording of this stated length can honestly take.

    The stated length is the client's word, and it is what the cost of recognising the
    recording will be reckoned from. Someone stating one second and uploading ten
    megabytes would be buying minutes of audio at the price of a second. Generous on
    purpose — a browser's default Opus runs several times a phone's AAC — so it catches
    the lie and not the encoder.
    """
    return duration_ms * VOICE_MAX_BYTES_PER_SECOND // 1000 + VOICE_HEADER_SLACK_BYTES


def storage_key(owner_id: uuid.UUID, extension: str) -> str:
    """`att/{owner}/{random}{ext}` — no file name in it, ever.

    A key ends up in URLs, and URLs end up in access logs, which outlive the row and
    fall outside a deletion request. "Q3 layoffs.xlsx" in a log line is a leak that
    survives deleting the file.
    """
    return f"att/{owner_id}/{uuid.uuid4().hex}{extension}"


async def read_within_limit(
    chunks: AsyncIterator[bytes], limit: int, announced: int | None = None
) -> bytes:
    """Read the body, refusing as early as it can be refused.

    Two checks, and they are not the same check twice. The announced length is what
    lets us answer 413 before a single byte of a huge file is read, which is the
    difference between a person seeing "too big" at once and seeing it after four
    minutes of uploading. The running total is the backstop for a header that lied,
    and it stops us holding more than the limit in memory whatever the client claims.
    """
    if announced is not None and announced > limit:
        raise FileTooLargeError("that file is too big")

    collected: list[bytes] = []
    total = 0
    async for chunk in chunks:
        total += len(chunk)
        if total > limit:
            raise FileTooLargeError("that file is too big")
        collected.append(chunk)
    if total == 0:
        raise UnsupportedFileError("that file is empty")
    return b"".join(collected)


MAX_CONCURRENT_UPLOADS = 4

_in_flight = 0


async def store_upload(
    session: AsyncSession,
    store: ObjectStore,
    owner: User,
    *,
    content_type: str | None,
    file_name: str | None,
    chunks: AsyncIterator[bytes],
    content_length: str | None = None,
    audio_duration_ms: str | None = None,
) -> Attachment:
    """Take a file, put it in the store, and record it as belonging to no message yet.

    The type is settled before the body is touched: refusing a .exe should not
    require receiving it first. A recording's stated length is judged at the same
    point, and a recording is held to its own, lower, size ceiling.

    Only a few at a time, because the per-upload cost is memory and the per-instance
    budget for it is fixed. Measured on a 25 MB photo: 49 MB held while the body is
    buffered — the incoming chunks and the joined result exist together — and 27 MB
    more while it is re-encoded. The process starts at ~98 MB and the plan gives it
    512, so four at once is roughly half of what is left and eight would be the whole
    of it. The per-person limit does not help here: it counts what one account sends
    in an hour, and this is about what a hundred accounts send in the same second.

    Refused rather than queued. Waiting would be gentler right up to the moment a
    slow uploader holds a slot for a minute, and a request that hangs with no
    explanation is worse than one that says "not now" and can be retried.

    The row is written after the object, so a failed upload leaves nothing behind. A
    row without its bytes would be the worse half of the trade: the reaper can find
    an object nobody claimed, but a row pointing at nothing is a broken message.
    """
    global _in_flight

    name = safe_file_name(file_name)
    normalized = settled_text_type(normalized_type(content_type), name)
    kind, extension = classify(normalized)
    voice = kind == "audio"
    duration = checked_duration(audio_duration_ms) if voice else None
    if _in_flight >= MAX_CONCURRENT_UPLOADS:
        raise ServiceBusyError("too many uploads at once, try that again in a moment")
    _in_flight += 1
    try:
        limit = settings.attachment_max_bytes
        by_length = False
        if duration is not None:
            ceiling = min(VOICE_MAX_BYTES, limit)
            room = room_for(duration)
            limit, by_length = min(ceiling, room), room < ceiling
        try:
            data = await read_within_limit(chunks, limit, declared_length(content_length))
        except FileTooLargeError:
            if by_length:
                raise BadRequestError("that recording is bigger than its length allows") from None
            if duration is not None:
                raise VoiceTooLongError("that recording is too big") from None
            raise
        await asyncio.to_thread(media.verify, normalized, data)

        width = height = None
        if kind == "image":
            data, width, height = await media.strip_metadata(data, normalized)
            if len(data) > settings.attachment_max_bytes:
                raise FileTooLargeError("that file is too big")

        key = storage_key(owner.id, extension)

        await store.put(key, data, normalized)

        attachment = Attachment(
            owner_id=owner.id,
            kind=kind,
            storage_key=key,
            file_name=name,
            content_type=normalized,
            size_bytes=len(data),
            width=width,
            height=height,
            duration_ms=duration,
        )
        session.add(attachment)
        try:
            await session.commit()
        except Exception:
            # The cleanup must not become the failure. Left bare, a store that is also
            # having a bad minute replaces the exception that brought us here, and the
            # client is told "storage" about what was really a database problem — with
            # the actual cause missing from Sentry. The object leaks either way; which
            # error gets reported is the part still worth getting right.
            await erase_objects([key], store)
            raise
    finally:
        _in_flight -= 1
    return attachment


async def attachments_for(
    session: AsyncSession, message_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, Attachment]:
    """The files on this page of messages, keyed by message. One query for all of them.

    A page holds up to a hundred messages, and asking per bubble would be a hundred
    round trips on every scroll — the classic N+1, and the reason `Attachment` has no
    relationship to `Message` to walk in the first place.

    Keyed by `message_id` rather than by attachment id because the caller has messages
    in hand and wants the file for each; the unique constraint on `message_id` is what
    makes that a dictionary rather than a list.

    A message deleted for everyone has no file as far as this is concerned. Deleting
    for everyone clears the text, the translations and the reactions, and the name of
    the file is often the most telling part of all of them — "Q3 layoffs.xlsx" outliving
    the deletion is the deletion not having happened. The bytes were already out of
    reach (`visible_file` refuses a deleted message), so what this closes is the name,
    the size and the shape travelling on in the history payload.

    Filtered here rather than in each caller: the row itself is removed when a message
    is deleted, but that is a different piece of code, and "the row will be gone by
    then" is an assumption rather than a guarantee.
    """
    ids = list(message_ids)
    if not ids:
        return {}
    rows = await session.scalars(
        select(Attachment)
        .join(Message, Message.id == Attachment.message_id)
        .where(Attachment.message_id.in_(ids), Message.deleted_at.is_(None))
    )
    return {attachment.message_id: attachment for attachment in rows}


async def translations_for(
    session: AsyncSession, attachment_ids: Iterable[uuid.UUID], target_lang: str
) -> dict[uuid.UUID, DocumentTranslation]:
    """These files in one reading language, keyed by file. One query for the page.

    Written next to `attachments_for` and always called with it, because the mistake
    this exists to avoid is the same one and it is invisible: a page holds up to a
    hundred messages, and asking per bubble turns opening a chat full of contracts into
    a hundred round trips. The pairing is the point — a third thing hung off an
    attachment belongs here too, not in a loop at the call site.

    One row per file at most, so a dictionary rather than a list: the unique pair on
    (file, language) that stops two people paying for one translation also happens to
    make this shape possible.

    No filtering by status. A `pending` row and a `failed` one are exactly what the
    client needs in order to show something other than the button.
    """
    ids = list(attachment_ids)
    if not ids:
        return {}
    rows = await session.scalars(
        select(DocumentTranslation).where(
            DocumentTranslation.attachment_id.in_(ids),
            DocumentTranslation.target_lang == target_lang,
        )
    )
    return {row.attachment_id: row for row in rows}


async def transcripts_for(
    session: AsyncSession, attachments: Iterable[Attachment], viewer_id: uuid.UUID
) -> dict[uuid.UUID, VoiceTranscript]:
    """The words of the recordings among these files, keyed by file. One query.

    Paired with `attachments_for` for the same reason `translations_for` is. Not for the
    viewer's own recordings: the speaker is never shown a "Show text" for what they said,
    and handing them the words would be paying for them to read it back.
    """
    ids = [f.id for f in attachments if f.kind == "audio" and f.owner_id != viewer_id]
    if not ids:
        return {}
    rows = await session.scalars(select(VoiceTranscript).where(VoiceTranscript.attachment_id.in_(ids)))
    return {row.attachment_id: row for row in rows}


SIGNED_URL_SECONDS = 10 * 60


INLINE_KINDS = frozenset({"image", "audio"})


def content_disposition(kind: str, file_name: str) -> str:
    """How the store should hand the file over, and under what name.

    Without this the name never survives the trip. The object key is a uuid, and a
    browser saving a file names it after the URL — so "Звіт за квартал.pdf" reached
    the recipient's disk as "9f1c8b2e4a3d....pdf". We store the real name and then
    threw it away at the last step.

    `inline` for images and recordings because the bubble renders them in place (an
    audio player on the web will not play what the browser is told to download);
    `attachment` for documents, which also settles what a browser does with a `text/plain` file served
    from a domain that is not ours.

    RFC 5987 encoding rather than a plain `filename=`: the value is a header, headers
    are latin-1, and most of these names are not.
    """
    layout = "inline" if kind in INLINE_KINDS else "attachment"
    return f"{layout}; filename*=UTF-8''{quote(file_name, safe='')}"


async def visible_file(
    session: AsyncSession, viewer_id: uuid.UUID, attachment_id: uuid.UUID
) -> Row | None:
    """The file, if this person is allowed to see it. One query.

    Returns the few columns its callers need rather than the whole row, so nobody
    starts reading a column this query never checked. A link needs three of them —
    where the bytes are, and the kind and name that decide how they are handed over.
    Ordering a translation needs the other two: what kind of file it is, and whether
    it is on a message at all.

    Two ways to be allowed, and the second replaces the first rather than adding to
    it. Before a file is sent it belongs to whoever uploaded it and to nobody else.
    Once it is on a message, membership of that conversation is the only thing that
    counts — including for the uploader, who loses the file along with the chat when
    they are removed from a group. Keeping "but I uploaded it" alive past that point
    would leave a former colleague holding a working link to a room they were
    removed from.

    A message hidden by this viewer ("delete for me", which is also how a block keeps a
    person's messages from the one who blocked them) takes its file out of their reach
    the same way a deleted one does. The id is not shown to them, but a file is the
    thing a stale id could still open, and what is hidden must be hidden everywhere.

    A message deleted for everyone takes its file out of reach here, in the same
    query. Removing the object itself is a separate job and not yet written — until
    it is, this clause is the only thing standing between a deleted photo and anyone
    who kept its id.
    """
    membership = select(ChatMember.id).where(
        ChatMember.chat_id == Message.chat_id, ChatMember.user_id == viewer_id
    )
    return (
        await session.execute(
            select(
                Attachment.storage_key,
                Attachment.kind,
                Attachment.file_name,
                Attachment.content_type,
                Attachment.message_id,
            )
            .outerjoin(Message, Message.id == Attachment.message_id)
            .where(
                Attachment.id == attachment_id,
                (
                    (Attachment.message_id.is_(None)) & (Attachment.owner_id == viewer_id)
                    | (Message.deleted_at.is_(None))
                    & membership.exists()
                    & ~hidden_for(viewer_id)
                ),
            )
        )
    ).first()


async def signed_link(
    session: AsyncSession, store: ObjectStore, viewer: User, attachment_id: uuid.UUID
) -> str:
    """A link that works for ten minutes and for whoever holds it.

    404 and not 403 for a file that is not yours: here, unlike the admin API, the
    existence of the id IS the secret. Answering "that exists but not for you" turns
    a guessed id into a way to learn what other people have sent each other.
    """
    found = await visible_file(session, viewer.id, attachment_id)
    if found is None:
        raise NotFoundError("attachment not found")
    return store.signed_url(
        found.storage_key,
        SIGNED_URL_SECONDS,
        content_disposition(found.kind, found.file_name),
    )


ORPHAN_MAX_AGE = dt.timedelta(hours=24)
REAP_INTERVAL_SECONDS = 60 * 60


async def reap_orphans(
    session: AsyncSession, store: ObjectStore, older_than: dt.timedelta = ORPHAN_MAX_AGE
) -> int:
    """Delete uploads that never became a message, and their bytes with them.

    An upload is stored before it is sent, so every cancelled send — the picker
    closed, the app killed, the network gone at the wrong second — leaves a row with
    no message and an object nobody will ever ask for. Without this they accumulate
    forever, and we pay for every one of them.

    A day, because the only thing separating "abandoned" from "in flight" is age, and
    the gap has to be wide enough to survive a phone that uploaded, went into a tunnel
    and came back. Nothing legitimate takes a day to press send.

    One statement, with the age test inside the DELETE rather than in a SELECT before
    it: a row that gets attached between the two would otherwise be deleted out from
    under the message that just claimed it.

    The rows go first and the objects after. The other order is worse in the only case
    that distinguishes them: if the store refuses, rows-first leaks an object nobody
    can see, and bytes-first leaves a row pointing at nothing — which is a broken
    message rather than a fraction of a cent.

    A failed delete is not lost with the row: `erase_objects` keeps the keys and the
    next round tries them again.
    """
    keys = list(
        await session.scalars(
            delete(Attachment)
            .where(
                Attachment.message_id.is_(None),
                Attachment.created_at < func.now() - older_than,
            )
            .returning(Attachment.storage_key)
        )
    )
    await session.commit()
    await erase_objects(keys, store)
    return len(keys)


async def clear_orphan_transcripts(session: AsyncSession) -> int:
    """Words with no recording behind them: a path that deleted a file without going
    through `keys_to_erase`. A safety net, not the mechanism."""
    cleared = await session.execute(
        update(VoiceTranscript)
        .where(
            VoiceTranscript.attachment_id.is_(None),
            or_(VoiceTranscript.text.is_not(None), VoiceTranscript.language.is_not(None)),
        )
        .values(text=None, language=None)
    )
    await session.commit()
    return cleared.rowcount


async def reap_orphan_attachments() -> None:
    """The supervised loop, on the worker half — see `background_plan`.

    Hourly and not oftener: nothing here is urgent, and every API instance running it
    would mean each one scanning and deleting the same rows.
    """
    store = object_store()
    while True:
        await asyncio.sleep(REAP_INTERVAL_SECONDS)
        try:
            retried = await retry_erasures(store)
        except Exception:
            logger.exception("could not retry erasing stored objects; will try next round")
            sentry_sdk.capture_exception()
        else:
            if retried:
                logger.info("erased %s stored object(s) an earlier deletion could not", retried)
        async with SessionLocal() as session:
            swept = await clear_orphan_transcripts(session)
            if swept:
                logger.error("%s transcript(s) outlived their recording; cleared", swept)
            removed = await reap_orphans(session, store)
        if removed:
            logger.info("removed %s upload(s) that never became a message", removed)


async def keys_to_erase(session: AsyncSession, *conditions) -> list[str]:
    """Every stored object about to be destroyed — read BEFORE the rows go.

    Trap П3 in the plan, and it is a trap because the natural order is the wrong one.
    Every deletion path that reaches a message takes its attachment row with it —
    directly, or by the cascade from `messages` or from `users` — and the row is the
    only thing that knows where the bytes are. Collect first, delete the rows, then
    delete the objects. Collected afterwards, the list is always empty and the
    deletion always looks like it worked.

    An uploaded file may have translated copies of itself, one per language, and those
    are stored objects like any other. They are gathered here rather than at the three
    call sites, because the call sites are what the trap catches: each of them names a
    condition on `attachments` and none of them has any reason to remember that a
    second table points into the store. A translated contract left behind after
    somebody deleted the original is not a cost problem, it is the deletion not having
    happened.

    The translation rows themselves are not deleted — they are what the company paid,
    and the budget reads them (see `DocumentTranslation.attachment_id`). What they say
    about the file goes here instead: its key and its name, a translated
    "Звільнення Q3.en.docx" being every bit as telling as the original. The deletion
    that follows then leaves each row pointing at nothing.

    The same goes for the words of a recording (`voice_transcripts`): cleared here, while
    the row can still be found through its file. The deletion that follows sets the link
    to NULL, after which nothing says whose words they are. The row stays as the bill.

    The uploads that never became a message are not reached from here, and need not be:
    the button that orders a translation lives on a message, so a row with no message
    has nothing pointing at it. `reap_orphans` deletes those and their bytes itself.
    """
    keys = list(await session.scalars(select(Attachment.storage_key).where(*conditions)))
    translations = DocumentTranslation.attachment_id.in_(select(Attachment.id).where(*conditions))
    keys += list(
        await session.scalars(
            select(DocumentTranslation.storage_key).where(
                translations, DocumentTranslation.storage_key.is_not(None)
            )
        )
    )
    await session.execute(
        update(VoiceTranscript)
        .where(VoiceTranscript.attachment_id.in_(select(Attachment.id).where(*conditions)))
        .values(text=None, language=None)
    )
    await session.execute(
        update(DocumentTranslation)
        .where(translations)
        .values(storage_key=None, file_name=None, content_type=None, size_bytes=None)
    )
    return keys


PENDING_ERASURES = "storage:erase-pending"
_RETRY_BATCH = 1000


async def erase_objects(keys: Sequence[str], store: ObjectStore | None = None) -> None:
    """Delete the bytes, once the rows that pointed at them are safely gone.

    After the commit, never before: the other order means a failed transaction leaves
    a message whose file has already been destroyed.

    Failure is not raised. What the person asked for — the message, the chat, the
    account — is deleted and committed by the time this runs, so raising would answer
    "deletion failed" about something that is already gone.

    It is not forgotten either, which it used to be. The row was the only thing that
    knew the key, and the row is gone, so a refused delete left the bytes in the store
    for good — a deleted "Звільнення Q3.xlsx" still sitting in the bucket, unreachable
    but not erased, which is the deletion not having happened. The keys go into a Redis
    set instead and `retry_erasures` tries them every hour until the store agrees. A key
    holds no name — `att/{owner}/{random}` — so the set says nothing about anyone.

    Every place that deletes stored bytes goes through here, for that reason: the upload
    that failed to commit, the reaper, the document worker and every deletion a person
    asks for.

    ponytail: if Redis refuses too, the keys are logged by count and lost as before.
    """
    if not keys:
        return
    try:
        await (store or object_store()).delete(keys)
    except Exception:
        logger.exception("could not erase %s stored object(s); keeping them to retry", len(keys))
        sentry_sdk.capture_exception()
        try:
            await redis_client.sadd(PENDING_ERASURES, *keys)
        except Exception:
            logger.exception("could not keep %s stored object(s) to retry; they stay", len(keys))


async def retry_erasures(store: ObjectStore) -> int:
    """Erase what an earlier deletion could not. A thousand at a time, hourly.

    Deleting a key that is already gone is not an error in the store, so a key that
    was erased by a later attempt in between is harmless to try again. Removed from the
    set only once the store has agreed; a failure leaves every one of them for the next
    round.
    """
    keys = await redis_client.srandmember(PENDING_ERASURES, _RETRY_BATCH)
    if not keys:
        return 0
    await store.delete(keys)
    await redis_client.srem(PENDING_ERASURES, *keys)
    return len(keys)
