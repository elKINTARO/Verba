import asyncio
import logging
import time
import uuid
from collections import Counter
from dataclasses import dataclass

import httpx
import sentry_sdk
from sqlalchemy import delete, select

from app.core.redis import redis_client
from app.db.session import SessionLocal
from app.models import Contact, Device, User
from app.services import chat as chat_service
from app.services.presence import hub

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
EXPO_RECEIPTS_URL = "https://exp.host/--/api/v2/push/getReceipts"
_EXPO_BATCH_LIMIT = 100
_RECEIPTS_BATCH_LIMIT = 1000
_TICKETS_KEY = "push:tickets"
_ADMIN_PUSH_KEY = "push:admins"
ADMIN_PUSH_INTERVAL_SECONDS = 60
RECEIPT_DELAY_SECONDS = 30 * 60
RECEIPT_KEPT_SECONDS = 24 * 60 * 60
RECEIPTS_INTERVAL_SECONDS = 15 * 60
_TIMEOUT_SECONDS = 10

logger = logging.getLogger(__name__)

_tasks: set[asyncio.Task] = set()

NEW_MESSAGE = {
    "uk": "Нове повідомлення",
    "en": "New message",
    "fr": "Nouveau message",
    "es": "Nuevo mensaje",
    "de": "Neue Nachricht",
    "pl": "Nowa wiadomość",
    "ru": "Новое сообщение",
    "it": "Nuovo messaggio",
    "nl": "Nieuw bericht",
    "tr": "Yeni mesaj",
    "ro": "Mesaj nou",
    "ar": "رسالة جديدة",
}
"""The plain knock: what a notification says when it has nothing of the message to say.

The sender's name is the title, this line is the body, and `data.chat_id` routes the
tap. It is what goes out for a photo or a file with no caption, for a translation that
failed, and for any caller that has no content to give.

A push does not travel to the phone the way every other frame in this app does. It
goes to Expo, then to Apple or Google, and each of them sees the payload in the
clear. That is the price of showing the message on a locked screen, and since
2026-10-16 it is a product decision: the text of a message, and the length of a voice
message, travel this way (`PushContent`). A document's own name does not, and neither
does the group's title — the one is the thing `storage_key` is careful to keep out of
a URL, the other tells the story the message would.

The sender's name travels as the title: the client asked for it (2026-09-22), knowing
that Apple or Google then see who writes to whom. It is the name the reader gave that
person in their contacts when there is one — the same name the app shows them — and
the account's own display name otherwise.

The reader's language rather than the sender's — per-USER language is the rule
everywhere else in the app. English is the fallback for a code that is not here,
which is also what a new account starts with.

One number does travel: `badge`, the unread count for the app icon. iOS sets the icon
from the push alone while the app is closed, so without it the number shown would be
whatever it was when the app last ran. A count says how busy someone is, not who wrote
or what — the least a badge can carry and still be right.
"""

VOICE_MESSAGE = {
    "uk": "Голосове повідомлення",
    "en": "Voice message",
    "fr": "Message vocal",
    "es": "Mensaje de voz",
    "de": "Sprachnachricht",
    "pl": "Wiadomość głosowa",
    "ru": "Голосовое сообщение",
    "it": "Messaggio vocale",
    "nl": "Spraakbericht",
    "tr": "Sesli mesaj",
    "ro": "Mesaj vocal",
    "ar": "رسالة صوتية",
}
"""What a notification calls a voice message, in the reader's language.

Only that it is one and how long it runs. What is said in it is not here and cannot be:
recognising speech is paid for per press (decision 09.10), so at the moment a push is
sent nobody has asked for the words.
"""

PUSH_TEXT_LIMIT = 180
"""How much of a message a notification carries. The lock screen cuts it anyway; this
keeps a four-thousand-character message from being posted to three companies whole."""


@dataclass(frozen=True)
class PushContent:
    """What a notification may say about the message: its text, or a voice message's length.

    The text is whatever this group of readers will read — the original for those who
    read the sender's language, the translation for the rest — decided by the caller,
    who knows which it is. Empty means the plain knock.
    """

    text: str | None = None
    voice_ms: int | None = None


def clock(milliseconds: int) -> str:
    """`23400` -> `0:23`. Whole seconds, rounded down, as a player counts them."""
    seconds = milliseconds // 1000
    return f"{seconds // 60}:{seconds % 60:02d}"


def _shorten(text: str) -> str:
    """One line, at most `PUSH_TEXT_LIMIT` characters: line breaks become spaces."""
    line = " ".join(text.split())
    if len(line) <= PUSH_TEXT_LIMIT:
        return line
    return line[: PUSH_TEXT_LIMIT - 1].rstrip() + "…"


def _line(content: "PushContent | None", language: str) -> str:
    if content is not None:
        if content.text and content.text.strip():
            return _shorten(content.text)
        if content.voice_ms is not None:
            word = VOICE_MESSAGE.get(language, VOICE_MESSAGE["en"])
            return f"🎤 {word} · {clock(content.voice_ms)}"
    return NEW_MESSAGE.get(language, NEW_MESSAGE["en"])


NEW_REPORT = {
    "uk": "Нова скарга",
    "en": "New report",
    "fr": "Nouveau signalement",
    "es": "Nueva denuncia",
    "de": "Neue Meldung",
    "pl": "Nowe zgłoszenie",
    "ru": "Новая жалоба",
    "it": "Nuova segnalazione",
    "nl": "Nieuwe melding",
    "tr": "Yeni şikayet",
    "ro": "Raport nou",
    "ar": "بلاغ جديد",
}
"""What an administrator is told when someone reports a message: that there is one,
and nothing about it. The same reasoning as `NEW_MESSAGE`, with less to give — no name,
no chat, no reason, no text, because the payload crosses Expo, Apple and Google in the
clear and a report is about the worst thing in the app to read there. `data.kind`
routes the tap to the queue, where the evidence is shown behind the administrator's
login. No badge: the icon number is the unread count, and this is not a message."""


def notify_offline_later(
    user_ids, chat_id: uuid.UUID, sender_id: uuid.UUID, content: PushContent | None = None
) -> None:
    """Schedule a push to whichever of user_ids are offline, and return at once.

    Called from the WS send path and the translation worker — both are latency
    paths that must not wait ~200 ms on an external HTTP call.
    """
    task = asyncio.create_task(_notify_offline(list(user_ids), chat_id, sender_id, content))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _notify_offline(
    user_ids, chat_id: uuid.UUID, sender_id: uuid.UUID, content: PushContent | None = None
) -> None:
    """Offline means the PERSON, not the device — and that is a decision.

    One live socket anywhere silences every phone that person owns. Sitting at the
    laptop with Verba open means the phone in your pocket stays quiet, which is the
    behaviour you want and the reason presence is tracked per user.

    The cost is the other case: a laptop left open in an empty office keeps the phone
    silent all afternoon. Fixing that means per-device delivery — the socket would have
    to say which installation it belongs to, so a push could go to every device except
    that one. Presence is a user-level set in Redis today (`hub.online_among`), so this
    is a schema and protocol change, not a condition to flip here. Left as is on
    purpose; a test holds it.
    """
    try:
        online = await hub.online_among(user_ids)
        offline = [u for u in user_ids if str(u) not in online]
        if not offline:
            return
        async with SessionLocal() as session:
            rows = list(
                await session.execute(
                    select(Device.push_token, User.reading_language, Device.user_id)
                    .join(User, User.id == Device.user_id)
                    .where(Device.user_id.in_(offline))
                )
            )
            if not rows:
                return
            unread = await chat_service.unread_totals(session, list({user for *_, user in rows}))
            names = await _sender_names(session, sender_id, offline)
        messages = [
            {
                "to": token,
                **_title_and_body(names.get(user), _line(content, language)),
                "sound": "default",
                "badge": unread.get(user, 0),
                "data": {"chat_id": str(chat_id)},
            }
            for token, language, user in rows
        ]
        await _send(messages)
    except Exception:
        logger.exception("push notification failed for chat %s", chat_id)
        sentry_sdk.capture_exception()


def notify_admins_later() -> None:
    """Tell every administrator a report is waiting, and return at once.

    Called after the report is committed, so a tap lands on a queue that already holds
    it. No presence check, unlike a message: nothing is sent over the socket for a
    report, so an administrator with the app open would otherwise never hear of it.
    """
    task = asyncio.create_task(_notify_admins_once_a_minute())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _notify_admins_once_a_minute() -> None:
    """One push to the administrators per minute, however many reports come in.

    Sign-up is open, so accounts cost nothing and the per-person report limit does not
    bound the total: a handful of them could ring every administrator's phone all day.
    The first report in a minute rings, the rest wait in the queue the push points at.

    Fails open. If Redis cannot be asked, the push goes out: a report nobody is told
    about is worse than one told twice.
    """
    try:
        due = await redis_client.set(_ADMIN_PUSH_KEY, 1, nx=True, ex=ADMIN_PUSH_INTERVAL_SECONDS)
    except Exception:
        logger.exception("could not rate limit the push to administrators; sending it")
        due = True
    if due:
        await _notify_admins()


async def _notify_admins() -> None:
    try:
        async with SessionLocal() as session:
            rows = list(
                await session.execute(
                    select(Device.push_token, User.reading_language)
                    .join(User, User.id == Device.user_id)
                    .where(User.is_admin)
                )
            )
        await _send(
            [
                {
                    "to": token,
                    "title": NEW_REPORT.get(language, NEW_REPORT["en"]),
                    "sound": "default",
                    "data": {"kind": "content_report"},
                }
                for token, language in rows
            ]
        )
    except Exception:
        logger.exception("push notification to administrators failed")
        sentry_sdk.capture_exception()


async def _send(messages: list[dict]) -> None:
    """Hand the messages to Expo in batches, then deal with what it says back."""
    tokens = [message["to"] for message in messages]
    for start in range(0, len(messages), _EXPO_BATCH_LIMIT):
        batch = messages[start : start + _EXPO_BATCH_LIMIT]
        batch_tokens = tokens[start : start + _EXPO_BATCH_LIMIT]
        tickets = await _post_batch(batch)
        await _prune_dead_tokens(batch_tokens, tickets)
        await _remember_tickets(batch_tokens, tickets)


def _title_and_body(sender: str | None, sentence: str) -> dict:
    return {"title": sender, "body": sentence} if sender else {"title": sentence}


async def _sender_names(session, sender_id: uuid.UUID, readers) -> dict[uuid.UUID, str]:
    """What each reader calls the sender: their own alias for them, else the display name."""
    display_name = (
        await session.scalar(select(User.display_name).where(User.id == sender_id)) or ""
    ).strip()
    aliases = dict(
        (
            await session.execute(
                select(Contact.owner_id, Contact.alias).where(
                    Contact.contact_user_id == sender_id, Contact.owner_id.in_(readers)
                )
            )
        ).all()
    )
    names = {reader: (aliases.get(reader) or "").strip() or display_name for reader in readers}
    return {reader: name for reader, name in names.items() if name}


async def _post_batch(messages: list[dict]) -> list[dict]:
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        response = await client.post(EXPO_PUSH_URL, json=messages)
        response.raise_for_status()
        return response.json().get("data") or []


async def _prune_dead_tokens(tokens: list[str], tickets: list[dict]) -> None:
    """Drop registrations Expo says are gone (app uninstalled, token rotated).

    Without this every uninstall haunts the table forever and every later
    message pays for a doomed request per ghost token.
    """
    dead = [
        token
        for token, ticket in zip(tokens, tickets)
        if (ticket.get("details") or {}).get("error") == "DeviceNotRegistered"
    ]
    if not dead:
        return
    await _delete_devices(dead)


async def _delete_devices(tokens: list[str]) -> None:
    async with SessionLocal() as session:
        await session.execute(delete(Device).where(Device.push_token.in_(tokens)))
        await session.commit()


async def _remember_tickets(tokens: list[str], tickets: list[dict]) -> None:
    """Keep what is needed to ask, later, whether each push actually arrived.

    A ticket only says Expo accepted the push. Whether Apple or Google took it comes
    back separately, as a receipt, some minutes later — and that is where most dead
    tokens show up: an app deleted from an iPhone is reported by Apple, not by Expo at
    the moment of sending. Reading tickets alone caught only the tokens Expo already
    knew were dead, so the rest stayed in `devices` for good and every later message
    paid a request for each of them.

    The token rides in the member itself — ticket id, a space, token — so one sorted
    set is the whole record, scored by when it was sent. Neither contains a space.
    """
    sent = {
        f"{ticket['id']} {token}": time.time()
        for token, ticket in zip(tokens, tickets)
        if ticket.get("status") == "ok" and ticket.get("id")
    }
    if sent:
        await redis_client.zadd(_TICKETS_KEY, sent)


async def _fetch_receipts(ticket_ids: list[str]) -> dict[str, dict]:
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        response = await client.post(EXPO_RECEIPTS_URL, json={"ids": ticket_ids})
        response.raise_for_status()
        return response.json().get("data") or {}


async def check_receipts_once() -> int:
    """Read the receipts that are due, drop the devices Apple or Google disowned.

    Due means sent at least half an hour ago: Expo's receipts are normally ready within
    fifteen minutes, and asking too early just returns nothing. Anything past a day is
    discarded unread, because Expo keeps receipts no longer than that.

    A ticket is forgotten once asked about, even when its receipt was not in the answer.
    ponytail: a receipt later than thirty minutes is missed, and its token is caught by
    the next push that gets one in time. Keeping unanswered tickets for another round
    would mean tracking how many rounds each has had, for a rare case.

    A failed request forgets nothing: the same tickets are asked about next round.

    Every other error is counted by its code and logged — never with a token. One of
    them matters more than the rest: `InvalidCredentials` means the push key is wrong,
    and then no notification reaches any iPhone at all.
    """
    now = time.time()
    await redis_client.zremrangebyscore(_TICKETS_KEY, "-inf", now - RECEIPT_KEPT_SECONDS)
    pruned = 0
    while True:
        due = await redis_client.zrangebyscore(
            _TICKETS_KEY, "-inf", now - RECEIPT_DELAY_SECONDS, start=0, num=_RECEIPTS_BATCH_LIMIT
        )
        if not due:
            return pruned
        token_of = dict(member.split(" ", 1) for member in due)
        receipts = await _fetch_receipts(list(token_of))

        errors = Counter(
            (receipt.get("details") or {}).get("error") or "unknown"
            for receipt in receipts.values()
            if receipt.get("status") == "error"
        )
        dead = [
            token_of[ticket_id]
            for ticket_id, receipt in receipts.items()
            if ticket_id in token_of
            and (receipt.get("details") or {}).get("error") == "DeviceNotRegistered"
        ]
        if dead:
            await _delete_devices(dead)
            pruned += len(dead)
        if errors:
            log = logger.error if "InvalidCredentials" in errors else logger.warning
            log("push receipts reported errors: %s", dict(errors))
        await redis_client.zrem(_TICKETS_KEY, *due)
        if len(due) < _RECEIPTS_BATCH_LIMIT:
            return pruned


async def check_push_receipts() -> None:
    """Supervised like the other housekeeping loops, and owned by the worker half."""
    while True:
        await asyncio.sleep(RECEIPTS_INTERVAL_SECONDS)
        try:
            pruned = await check_receipts_once()
        except Exception:
            logger.exception("could not read push receipts; will ask again next round")
            sentry_sdk.capture_exception()
            continue
        if pruned:
            logger.info("dropped %s device(s) whose push token is no longer registered", pruned)

