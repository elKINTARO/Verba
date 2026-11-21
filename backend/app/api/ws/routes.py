import asyncio
import json
import logging
import time
import uuid
from urllib.parse import urlsplit

import sentry_sdk
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from sqlalchemy import or_, select

from app.api.deps import rate_limit_ws_reaction, rate_limit_ws_send, rate_limit_ws_typing
from app.core.config import settings
from app.core.errors import AccountBannedError, BadRequestError, ForbiddenError, NotFoundError, RateLimitError
from app.core.redis import redis_client
from app.core.security import SESSION_COOKIE
from app.db.session import SessionLocal
from app.models import ChatMember, Message, User
from app.schemas.attachment import AttachmentRead
from app.schemas.ws import ReactionPayload, SendMessagePayload, TypingPayload
from app.services import attachments as attachments_service
from app.services import blocks as blocks_service
from app.services import chat as chat_service
from app.services import push
from app.services import reactions as reaction_service
from app.services.auth import authenticate_token
from app.services.presence import TooManyConnections, hub
from app.services.queue import enqueue_translation
from app.services.translation.detect import detect_language
from app.services.translation.service import READS_TRANSLATIONS, reads_in_original

logger = logging.getLogger(__name__)

router = APIRouter()

_AUTH_TIMEOUT_SECONDS = 5
_REVALIDATE_SECONDS = 60
_FRAME_MAX = 120
_FRAME_WINDOW_SECONDS = 10
_SNAPSHOT_REFRESH_SECONDS = 50
_SNAPSHOT_SEND_TIMEOUT_SECONDS = 5


class _FrameBudget:
    def __init__(self, limit: int | None = None, window: int | None = None) -> None:
        self._limit = _FRAME_MAX if limit is None else limit
        self._window = _FRAME_WINDOW_SECONDS if window is None else window
        self._window_start = time.monotonic()
        self._count = 0

    def allow(self) -> bool:
        now = time.monotonic()
        if now - self._window_start >= self._window:
            self._window_start = now
            self._count = 0
        self._count += 1
        return self._count <= self._limit


def _error(message: str, client_msg_id: str | None = None) -> dict:
    payload: dict = {"message": message}
    if client_msg_id:
        payload["client_msg_id"] = client_msg_id
    return {"type": "error", "payload": payload}


def _client_msg_id(raw: str) -> str | None:
    try:
        value = (json.loads(raw).get("payload") or {}).get("client_msg_id")
    except (json.JSONDecodeError, AttributeError, TypeError):
        return None
    return value if isinstance(value, str) else None


async def _authenticate(websocket: WebSocket) -> tuple[User, str] | None:
    try:
        raw = await asyncio.wait_for(websocket.receive_text(), timeout=_AUTH_TIMEOUT_SECONDS)
        envelope = json.loads(raw)
        if envelope.get("type") != "auth":
            return None
        token = (envelope.get("payload") or {}).get("token")
    except (
        asyncio.TimeoutError,
        WebSocketDisconnect,
        json.JSONDecodeError,
        AttributeError,
        KeyError,
        TypeError,
    ):
        return None
    if not isinstance(token, str):
        token = websocket.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    try:
        async with SessionLocal() as session:
            user = await authenticate_token(session, token)
    except AccountBannedError:
        return None
    return (user, token) if user is not None else None


async def _watch_session(websocket: WebSocket, token: str) -> None:
    while True:
        await asyncio.sleep(_REVALIDATE_SECONDS)
        try:
            async with SessionLocal() as session:
                still_valid = await authenticate_token(session, token) is not None
        except AccountBannedError:
            still_valid = False
        except Exception:
            logger.exception("session watcher check failed; retrying next interval")
            sentry_sdk.capture_exception()
            continue
        if not still_valid:
            await websocket.close(code=4401)
            return


def _origin_allowed(websocket: WebSocket) -> bool:
    """Refuse a browser origin we do not serve; let a missing one through.

    A WebSocket handshake is not subject to CORS, and it carries cookies. So without
    this the only thing between a page on another site and a socket opened as the
    signed-in user is `SameSite=Lax` — a promise the browser makes, not one we do.

    Absent means "not a browser": the phone app sends no Origin and authenticates with
    a bearer token in the first frame, so there is no cookie to abuse there.
    """
    origin = websocket.headers.get("origin")
    if origin is None:
        return True
    if _is_our_own_page(websocket, origin):
        return True
    return "*" in settings.cors_origins or origin in settings.cors_origins


def _is_our_own_page(websocket: WebSocket, origin: str) -> bool:
    """The client we serve ourselves is not a third party.

    Without this the socket refuses the page it was just downloaded from unless the
    deployment also remembers to list its own address in `CORS_ORIGINS` — and nothing
    says it must, because same-origin REST never needed it. The result is a client that
    signs in, loads history and uploads files, and cannot send a single message.

    Comparing the host alone is enough and is not spoofable from a browser: `Host` is
    the address the request was actually sent to, `Origin` is the page that sent it. A
    page on another site carries its own `Origin`, so the two differ and this returns
    False. Only a page served from this very host matches — which is the app itself.
    """
    host = websocket.headers.get("host")
    return bool(host) and urlsplit(origin).netloc == host


@router.websocket("/ws")
async def chat_socket(websocket: WebSocket) -> None:
    if not _origin_allowed(websocket):
        await websocket.close(code=4403)
        return
    await websocket.accept()
    auth = await _authenticate(websocket)
    if auth is None:
        await websocket.close(code=4401)  # unauthorized
        return
    user, token = auth

    try:
        connected = await hub.connect(user.id, websocket)
    except TooManyConnections:
        await websocket.close(code=4429)
        return

    watcher: asyncio.Task | None = None
    try:
        if connected:
            await _broadcast_presence(user, "online")
        await _send_presence_snapshot(user.id, websocket)
        watcher = asyncio.create_task(_watch_session(websocket, token))
        budget = _FrameBudget()
        while True:
            try:
                raw = await websocket.receive_text()
                binary = False
            except KeyError:
                binary = True
            if not budget.allow():
                await websocket.close(code=4429)
                return
            if binary:
                await websocket.send_json(_error("expected a text frame"))
                continue
            try:
                await _dispatch(user, websocket, raw)
            except Exception:
                sentry_sdk.capture_exception()
                await websocket.send_json(_error("internal error", _client_msg_id(raw)))
    except WebSocketDisconnect:
        pass
    finally:
        if watcher is not None:
            watcher.cancel()
        if await hub.disconnect(user.id, websocket):
            await _broadcast_presence(user, "offline")


async def _dispatch(user: User, websocket: WebSocket, raw: str) -> None:
    try:
        envelope = json.loads(raw)
        frame_type = envelope.get("type")
        payload = envelope.get("payload")
    except (json.JSONDecodeError, AttributeError):
        await websocket.send_json(_error("malformed frame"))
        return
    if not isinstance(payload, dict):
        payload = {}

    try:
        if frame_type == "message.send":
            await _on_send(user, websocket, SendMessagePayload(**payload))
        elif frame_type == "typing":
            await _on_typing(user, TypingPayload(**payload))
        elif frame_type == "reaction.set":
            await _on_reaction(user, websocket, ReactionPayload(**payload))
        else:
            await websocket.send_json(_error("unknown frame type"))
    except ValidationError:
        client_msg_id = payload.get("client_msg_id")
        await websocket.send_json(
            _error("invalid payload", client_msg_id if isinstance(client_msg_id, str) else None)
        )


async def _on_reaction(user: User, websocket: WebSocket, payload: ReactionPayload) -> None:
    """No push and no unread bump — a 👍 is an acknowledgement, not a message.

    The whole summary goes out rather than a delta: it is a handful of ids, and a
    client that missed a frame while backgrounded then repairs itself on the next
    reaction instead of drifting.
    """
    try:
        await rate_limit_ws_reaction(user.id)
    except RateLimitError:
        await websocket.send_json(_error("reacting too fast"))
        return
    async with SessionLocal() as session:
        try:
            message = await reaction_service.set_reaction(
                session, user.id, payload.message_id, payload.emoji
            )
        except NotFoundError:
            await websocket.send_json(_error("message not found"))
            return
        except BadRequestError:
            await websocket.send_json(_error("unsupported reaction"))
            return
        await session.commit()
        chat_id = message.chat_id
        seen = await reaction_service.as_seen_by(session, message)

    try:
        for member_ids, summary in seen:
            await hub.send_to_users(
                member_ids,
                {
                    "type": "reaction.update",
                    "payload": {
                        "chat_id": str(chat_id),
                        "message_id": str(payload.message_id),
                        "reactions": [
                            {
                                "emoji": group["emoji"],
                                "user_ids": [str(uid) for uid in group["user_ids"]],
                            }
                            for group in summary
                        ],
                    },
                },
            )
    except Exception:
        logger.exception("reaction fan-out failed for message %s", payload.message_id)


SENT_TTL_SECONDS = 15 * 60
CLAIM_TTL_SECONDS = 30


def _sent_key(user_id: uuid.UUID, client_msg_id: str) -> str:
    return f"ws:sent:{user_id}:{client_msg_id}"


async def _attachment_json(session, message_id: uuid.UUID) -> dict | None:
    stored = (await attachments_service.attachments_for(session, [message_id])).get(message_id)
    if stored is None:
        return None
    return AttachmentRead.model_validate(stored).model_dump(mode="json")


def _message_frames(message: Message, client_msg_id: str, attachment: dict | None) -> list[dict]:
    created_at = message.created_at.isoformat()
    return [
        {
            "type": "message.ack",
            "payload": {
                "client_msg_id": client_msg_id,
                "message_id": str(message.id),
                "chat_id": str(message.chat_id),
                "created_at": created_at,
            },
        },
        {
            "type": "message.new",
            "payload": {
                "message_id": str(message.id),
                "chat_id": str(message.chat_id),
                "sender_id": str(message.sender_id),
                "text": message.original_text,
                "source_lang": message.source_lang,
                "style": message.style,
                "reply_to_id": str(message.reply_to_id) if message.reply_to_id else None,
                "created_at": created_at,
                "client_msg_id": client_msg_id,
                "attachment": attachment,
            },
        },
    ]


async def _answer_a_repeat(websocket: WebSocket, stored_id: str | None, client_msg_id: str) -> None:
    """The sender never heard back and sent it again — usually the connection dropped
    between our commit and the ack. Everyone else already has the message; only this
    socket needs the ack. Empty means the first attempt is still being written, and
    its own frames reach every socket the sender has."""
    if not stored_id:
        return
    async with SessionLocal() as session:
        message = await session.get(Message, uuid.UUID(stored_id))
        if message is None:
            return
        attachment = await _attachment_json(session, message.id)
    for frame in _message_frames(message, client_msg_id, attachment):
        await websocket.send_json(frame)


async def _on_send(user: User, websocket: WebSocket, payload: SendMessagePayload) -> None:
    try:
        await rate_limit_ws_send(user.id)
    except RateLimitError:
        await websocket.send_json(_error("sending too fast", payload.client_msg_id))
        return
    sent_key = _sent_key(user.id, payload.client_msg_id)
    if not await redis_client.set(sent_key, "", nx=True, ex=CLAIM_TTL_SECONDS):
        await _answer_a_repeat(websocket, await redis_client.get(sent_key), payload.client_msg_id)
        return
    try:
        message, member_ids, untranslated_ids, attachment = await _store(
            user, websocket, payload, sent_key
        )
    except BaseException:
        await _release_if_unwritten(sent_key)
        raise
    if message is None:
        await _release_if_unwritten(sent_key)
        return

    ack, new = _message_frames(message, payload.client_msg_id, attachment)
    await websocket.send_json(ack)
    try:
        await hub.send_to_users(member_ids, new)
        notify = untranslated_ids
        content = push.PushContent(text=message.original_text)
        if not message.original_text:
            notify = [member for member in member_ids if member != user.id]
            content = _recording_content(attachment)
        if notify:
            push.notify_offline_later(notify, payload.chat_id, user.id, content)
        if message.original_text:
            await enqueue_translation(message.id)
    except Exception:
        logger.exception("post-ack fan-out failed for message %s", message.id)
        sentry_sdk.capture_exception()


def _recording_content(attachment: dict | None) -> "push.PushContent | None":
    """A voice message announces its length; any other message without text, nothing."""
    if attachment is None or attachment["kind"] != "audio":
        return None
    return push.PushContent(voice_ms=attachment["duration_ms"])


async def _release_if_unwritten(sent_key: str) -> None:
    """Let a retry through when nothing was written. Once the key names a message it
    stays: a failure after the commit must not turn the retry into a second copy."""
    if await redis_client.get(sent_key) == "":
        await redis_client.delete(sent_key)


async def _store(user: User, websocket: WebSocket, payload: SendMessagePayload, sent_key: str):
    """Write the message. None when it was refused, with the refusal already sent."""
    async with SessionLocal() as session:
        sender = await session.get(User, user.id) or user
        source_lang = await detect_language(
            payload.text, sender.reading_language, sender.understood_languages or ()
        )
        try:
            message = await chat_service.send_message(
                session,
                sender,
                payload.chat_id,
                payload.text,
                source_lang,
                payload.reply_to_id,
                payload.attachment_id,
            )
        except NotFoundError:
            await websocket.send_json(_error("not a member of this chat", payload.client_msg_id))
            return None, [], [], None
        except (BadRequestError, ForbiddenError) as refusal:
            await websocket.send_json(_error(refusal.message, payload.client_msg_id))
            return None, [], [], None
        await session.commit()
        await redis_client.set(sent_key, str(message.id), ex=SENT_TTL_SECONDS)
        member_ids = await chat_service.readers_of(session, message)
        untranslated_ids = [
            reader
            for reader in await session.scalars(
                select(User.id)
                .join(ChatMember, ChatMember.user_id == User.id)
                .where(
                    ChatMember.chat_id == payload.chat_id,
                    User.id != user.id,
                    or_(reads_in_original(source_lang), ~READS_TRANSLATIONS),
                )
            )
            if reader in member_ids
        ]
        attachment = None
        if payload.attachment_id is not None:
            attachment = await _attachment_json(session, message.id)
    return message, member_ids, untranslated_ids, attachment


async def _on_typing(user: User, payload: TypingPayload) -> None:
    try:
        await rate_limit_ws_typing(user.id)
    except RateLimitError:
        return
    async with SessionLocal() as session:
        member_ids = await chat_service.chat_member_ids(session, payload.chat_id)
        if user.id not in member_ids:
            return
        partner = await chat_service.direct_partner(session, payload.chat_id, user.id)
        if partner is not None and await blocks_service.has_blocked(session, partner, user.id):
            return
    await hub.send_to_users(
        member_ids - {user.id},
        {"type": "typing", "payload": {"chat_id": str(payload.chat_id), "user_id": str(user.id)}},
    )


async def _broadcast_presence(user: User, status: str) -> None:
    async with SessionLocal() as session:
        partners = await chat_service.chat_partner_ids(session, user.id)
    await hub.send_to_users(
        partners, {"type": "presence.update", "payload": {"user_id": str(user.id), "status": status}}
    )


async def _send_presence_snapshot(user_id: uuid.UUID, websocket: WebSocket) -> None:
    async with SessionLocal() as session:
        partners = await chat_service.chat_partner_ids(session, user_id)
    online = await hub.online_among(partners)
    await websocket.send_json({"type": "presence.snapshot", "payload": {"online": list(online)}})


async def _refresh_snapshots_once() -> None:
    for user_id, ws in hub.local_connections():
        try:
            await asyncio.wait_for(
                _send_presence_snapshot(user_id, ws), timeout=_SNAPSHOT_SEND_TIMEOUT_SECONDS
            )
        except Exception:
            logger.debug("periodic presence snapshot skipped a socket", exc_info=True)


async def refresh_presence_snapshots() -> None:
    while True:
        await asyncio.sleep(_SNAPSHOT_REFRESH_SECONDS)
        await _refresh_snapshots_once()
