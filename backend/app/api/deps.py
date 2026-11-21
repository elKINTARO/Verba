import logging
from ipaddress import ip_address, ip_network

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AuthError, ForbiddenError, NotFoundError, RateLimitError
from app.core.redis import redis_client
from app.core.security import SESSION_COOKIE
from app.db.session import SessionLocal
from app.models import User
from app.services.auth import authenticate_token
from app.services.sms.base import SmsSender
from app.services.sms.factory import create_sms_sender
from app.services.storage.base import ObjectStore
from app.services.storage.factory import object_store

WS_SEND_MAX = 30
WS_SEND_WINDOW_SECONDS = 10
WS_TYPING_MAX = 20
WS_TYPING_WINDOW_SECONDS = 10
WS_REACTION_MAX = 15
WS_REACTION_WINDOW_SECONDS = 10
EDIT_MAX = 20
EDIT_WINDOW_SECONDS = 60

TRANSLATE_REQUEST_MAX = 30
TRANSLATE_REQUEST_WINDOW_SECONDS = 60
# The client asks once typing pauses, so a fast typist makes about one a second at
# the very most. Past that the client is looping, and every call can cost a model call.
TRANSLATION_PREVIEW_MAX = 60
TRANSLATION_PREVIEW_WINDOW_SECONDS = 60
TRANSLATION_REPORT_MAX = 20
TRANSLATION_REPORT_WINDOW_SECONDS = 3600
BLOCK_MAX = 30
BLOCK_WINDOW_SECONDS = 60
CONTENT_REPORT_MAX = 20
CONTENT_REPORT_WINDOW_SECONDS = 3600
PHONE_LOOKUP_MAX = 20
PHONE_LOOKUP_WINDOW_SECONDS = 60
SEARCH_MAX = 40
SEARCH_WINDOW_SECONDS = 60
HISTORY_MAX = 120
HISTORY_WINDOW_SECONDS = 60
OPEN_CHAT_MAX = 30
OPEN_CHAT_WINDOW_SECONDS = 60
PHONE_REQUEST_MAX = 15
PHONE_REQUEST_WINDOW_SECONDS = 3600
PHONE_VERIFY_MAX = 30
PHONE_VERIFY_WINDOW_SECONDS = 600
PROFILE_UPDATE_MAX = 20
PROFILE_UPDATE_WINDOW_SECONDS = 60
ADMIN_MAX = 60
ADMIN_WINDOW_SECONDS = 60
ATTACHMENT_MAX = 30
ATTACHMENT_WINDOW_SECONDS = 3600
ATTACHMENT_FETCH_MAX = 600
ATTACHMENT_FETCH_WINDOW_SECONDS = 60
VOICE_TEXT_MAX = 60
VOICE_TEXT_WINDOW_SECONDS = 3600
DOCUMENT_TRANSLATE_MAX = 10
DOCUMENT_TRANSLATE_WINDOW_SECONDS = 3600

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False)

async def get_session():
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise

async def get_current_user(
        request: Request,
        creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
        session: AsyncSession = Depends(get_session),
) -> User:
    token = creds.credentials if creds else request.cookies.get(SESSION_COOKIE)
    if not token:
        raise AuthError("missing credentials")
    user = await authenticate_token(session, token)
    if user is None:
        raise AuthError("invalid token")
    return user


async def get_current_admin(user: User = Depends(get_current_user)) -> User:
    """A dependency rather than a line inside each admin handler.

    The difference is what happens when somebody adds the next endpoint: a check
    written by hand can be left out of one route and nothing looks wrong until that
    route is found. A dependency is in the signature, where its absence is visible —
    and a test walks every route under /api/admin to prove none is missing it.

    403 and not 404: hiding the existence of the admin API buys nothing here. Every
    colleague can read the client bundle, so the routes are public knowledge; the
    secret is who may call them, and that is what this refuses.

    """
    if not user.is_admin:
        raise ForbiddenError("administrators only")
    await _rate_limit(f"rl:admin:{user.id}", ADMIN_MAX, ADMIN_WINDOW_SECONDS)
    return user


async def get_people_admin(admin: User = Depends(get_current_admin)) -> User:
    """The half of the panel that shows and manages people — only behind the gate.

    With sign-up open (`INVITE_ONLY=false`) there is no list to manage, and the people
    screen would be every user's phone number behind an account anyone who knows the
    demo code can walk into. So those routes answer 404 then, administrators included.
    What stays open is what holds no one's personal data: costs, and appointing an
    administrator by a number the appointer already knows.
    """
    if not settings.invite_only:
        raise NotFoundError("not found")
    return admin

def _client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    if not _is_trusted_proxy(peer):
        return peer
    forwarded = request.headers.get("x-forwarded-for", "")
    client = forwarded.split(",")[0].strip()
    return client or peer


def _is_trusted_proxy(peer: str) -> bool:
    """Match a peer against TRUSTED_PROXIES, which may hold IPs or CIDR blocks.

    A managed platform hands us the request from an internal address that is not
    stable enough to pin — so with exact-match only, every user of the deployment
    collapsed into one rate-limit bucket and 15 code requests per hour were shared
    by everybody. CIDR entries fix that without loosening anything: the wildcard
    ban in Settings still stands, and private ranges are unroutable, so no
    external client can present such a peer address to forge the header.
    """
    try:
        addr = ip_address(peer)
    except ValueError:
        return False
    for entry in settings.trusted_proxies:
        try:
            if addr in ip_network(entry, strict=False):
                return True
        except ValueError:
            continue
    return False


async def _rate_limit(key: str, limit: int, window_seconds: int) -> None:
    try:
        async with redis_client.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            count, _ = await pipe.execute()
    except Exception:
        logger.exception(
            "rate limiter unavailable (%s bucket); refusing the request",
            key.split(":")[1] if ":" in key else "unknown",
        )
        raise RateLimitError("rate limiting unavailable, try again later") from None
    if count > limit:
        raise RateLimitError("too many requests, try again later")


async def rate_limit_ws_send(user_id) -> None:
    await _rate_limit(f"rl:ws:{user_id}", WS_SEND_MAX, WS_SEND_WINDOW_SECONDS)


async def rate_limit_ws_typing(user_id) -> None:
    await _rate_limit(f"rl:typing:{user_id}", WS_TYPING_MAX, WS_TYPING_WINDOW_SECONDS)


async def rate_limit_ws_reaction(user_id) -> None:
    await _rate_limit(f"rl:reaction:{user_id}", WS_REACTION_MAX, WS_REACTION_WINDOW_SECONDS)


async def rate_limit_edit(user_id) -> None:
    await _rate_limit(f"rl:edit:{user_id}", EDIT_MAX, EDIT_WINDOW_SECONDS)


async def rate_limit_translation_request(user_id) -> None:
    await _rate_limit(
        f"rl:translate:{user_id}", TRANSLATE_REQUEST_MAX, TRANSLATE_REQUEST_WINDOW_SECONDS
    )


async def rate_limit_translation_preview(user_id) -> None:
    await _rate_limit(
        f"rl:tr-preview:{user_id}", TRANSLATION_PREVIEW_MAX, TRANSLATION_PREVIEW_WINDOW_SECONDS
    )


async def rate_limit_translation_report(user_id) -> None:
    """Twenty complaints an hour. Nobody reads a bad translation that often; a client
    looping on this endpoint would fill the linguists' queue with rows they have to
    read one by one, which is the expensive part."""
    await _rate_limit(
        f"rl:tr-report:{user_id}", TRANSLATION_REPORT_MAX, TRANSLATION_REPORT_WINDOW_SECONDS
    )


async def rate_limit_block(user_id) -> None:
    """Blocking and unblocking share one bucket. Nobody does either thirty times a
    minute by hand; a client that does is looping, and each call is a database write
    that also tells it whether an account id exists."""
    await _rate_limit(f"rl:block:{user_id}", BLOCK_MAX, BLOCK_WINDOW_SECONDS)


async def rate_limit_content_report(user_id) -> None:
    """Twenty an hour, as for translation reports, in a bucket of its own. Every report
    is a card an administrator has to read and a push to all of them, so a client
    looping here would cost people their attention, not just the database."""
    await _rate_limit(
        f"rl:ct-report:{user_id}", CONTENT_REPORT_MAX, CONTENT_REPORT_WINDOW_SECONDS
    )


async def rate_limit_phone_lookup(user_id) -> None:
    await _rate_limit(f"rl:phone-lookup:{user_id}", PHONE_LOOKUP_MAX, PHONE_LOOKUP_WINDOW_SECONDS)


async def rate_limit_search(user_id) -> None:
    await _rate_limit(f"rl:search:{user_id}", SEARCH_MAX, SEARCH_WINDOW_SECONDS)


async def rate_limit_history(user_id) -> None:
    """The chat list and a page of messages — the two heaviest reads in the app.

    They were the last expensive endpoints with no ceiling at all, while everything
    around them had one. Each is around six queries, and a page carries up to a
    hundred messages with their files, translations, reactions and senders — so a
    client looping on either is the cheapest way left to keep the database busy, and
    an ordinary account is all it takes.

    Two a second, which nobody reaches by hand: opening the app is one list and a
    handful of chats, and scrolling a long history asks for a page per screenful.
    Both endpoints share the bucket on purpose — a loop would otherwise simply
    alternate between them.
    """
    await _rate_limit(f"rl:history:{user_id}", HISTORY_MAX, HISTORY_WINDOW_SECONDS)


async def rate_limit_open_chat(user_id) -> None:
    await _rate_limit(f"rl:openchat:{user_id}", OPEN_CHAT_MAX, OPEN_CHAT_WINDOW_SECONDS)


async def rate_limit_profile_update(user_id) -> None:
    await _rate_limit(
        f"rl:profile:{user_id}", PROFILE_UPDATE_MAX, PROFILE_UPDATE_WINDOW_SECONDS
    )


async def rate_limit_phone_request(request: Request) -> None:
    await _rate_limit(
        f"rl:phone_req:{_client_ip(request)}", PHONE_REQUEST_MAX, PHONE_REQUEST_WINDOW_SECONDS
    )


async def rate_limit_phone_verify(request: Request) -> None:
    await _rate_limit(
        f"rl:phone_vfy:{_client_ip(request)}", PHONE_VERIFY_MAX, PHONE_VERIFY_WINDOW_SECONDS
    )


async def rate_limit_attachment_upload(user_id) -> None:
    """Per hour, per person. An upload costs storage that is paid for by the month
    and never gives itself back, so the limit that matters here is a slow one — not
    the burst limit that protects the socket."""
    await _rate_limit(f"rl:attach:{user_id}", ATTACHMENT_MAX, ATTACHMENT_WINDOW_SECONDS)


async def rate_limit_attachment_fetch(user_id) -> None:
    """A runaway guard, not a security boundary, and the number says so.

    Scrolling a chat full of photos really does ask for a hundred links in a minute,
    so a tight limit here would break ordinary use to prevent nothing: the caller
    already has access to every file it can ask about. Ten a second is past anything
    a person does and still stops a loop from hammering the database.
    """
    await _rate_limit(
        f"rl:attach_get:{user_id}", ATTACHMENT_FETCH_MAX, ATTACHMENT_FETCH_WINDOW_SECONDS
    )


async def rate_limit_document_translation(user_id) -> None:
    """The strictest limit in the app, because it guards the most expensive button.

    A fifty-page contract is roughly $0.65 to translate into one language, so this is
    the only request a person can make where a single press is worth cents rather than
    fractions of one. Ten an hour, and per hour rather than per minute for the same
    reason uploads are: what needs limiting is the total, not the burst.

    It counts presses, not translations: pressing again on a file already ordered
    costs nothing but is still counted here, because the limiter runs before anything
    reads the database and that is the point of it. Ten presses an hour is well past
    what a person does by hand, and a client that gets there is looping.
    """
    await _rate_limit(
        f"rl:doc-translate:{user_id}", DOCUMENT_TRANSLATE_MAX, DOCUMENT_TRANSLATE_WINDOW_SECONDS
    )


async def rate_limit_voice_text(user_id) -> None:
    """Per hour, per person, on the button that makes the app pay to recognise speech.

    Counts presses, not recognitions: pressing on words already there costs nothing but
    is still counted, because the limiter runs before anything reads the database. Sixty
    an hour is well past what a person does by hand.
    """
    await _rate_limit(f"rl:voice-text:{user_id}", VOICE_TEXT_MAX, VOICE_TEXT_WINDOW_SECONDS)


def get_sms_sender() -> SmsSender:
    return create_sms_sender()


async def get_object_store() -> ObjectStore:
    """The dependency form. Async on purpose: FastAPI runs a synchronous dependency
    in a thread pool, and spending a thread hop on a cached dictionary lookup is a
    cost with nothing on the other side of it.""" 
    return object_store()