import hashlib
import hmac
import logging
import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AccountBannedError, AuthError, NoAccessError, RateLimitError
from app.core.phone import normalize_phone
from app.core.redis import redis_client
from app.models import User
from app.services import allowlist, blocks
from app.services.sms.base import SmsSender
from app.services.sms.text import build_code_sms

_CODE_TTL_SECONDS = 600
_CODE_DIGITS = 6
_MAX_VERIFY_ATTEMPTS = 5
_MAX_SENDS = 5
_SEND_WINDOW_SECONDS = 3600
_DEFAULT_READING_LANGUAGE = "en"

logger = logging.getLogger(__name__)


_CODE_KEY_LABEL = b"verba:verification-code"


def _hash_code(code: str) -> str:
    """The stored form of a code, under a key of its own.

    The key used to be the JWT signing secret itself — one secret doing two jobs, so
    anything that ever handled the code hashes was handling the key that mints
    sessions. Harmless as HMAC goes, since HMAC does not give its key away, but it is
    the kind of sharing that stops being harmless the day someone logs, caches or
    compares one of these values somewhere new.

    Derived from that secret rather than read from a new variable: separation without
    another thing a deployment has to remember to set. Knowing the derived key tells
    you nothing about the secret it came from.

    Changing this invalidates codes already issued, for at most `_CODE_TTL_SECONDS`
    after a deploy: whoever is mid-sign-in is told the code is wrong and asks again.
    """
    key = hmac.new(settings.jwt_secret.encode(), _CODE_KEY_LABEL, hashlib.sha256).digest()
    return hmac.new(key, code.encode(), hashlib.sha256).hexdigest()


def _code_key(phone: str) -> str:
    return f"otp:code:{phone}"


def _attempts_key(phone: str) -> str:
    return f"otp:attempts:{phone}"


def _sends_key(phone: str) -> str:
    return f"otp:sends:{phone}"


async def _count(key: str, window_seconds: int) -> int:
    """One more against this counter, and a clock on it, in a single step.

    It used to be two commands — count, then set the expiry only if the count was 1 —
    and a Redis blip between them left a counter that never expires. For the send
    counter that meant a number locked out of sign-in for good: nothing ever deletes
    that key, and no screen in the app can. Reproduced by failing the second command.

    `nx=True` rather than "only on the first": it sets a clock wherever one is missing,
    so a counter already stranded by the old code heals on its owner's next request
    instead of waiting for someone with a Redis console.
    """
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)
        count, _ = await pipe.execute()
    return count


async def _user_by_phone(session: AsyncSession, phone: str) -> User | None:
    return await session.scalar(select(User).where(User.phone == phone))


async def request_code(
    session: AsyncSession, phone: str, sender: SmsSender, language: str | None = None
) -> None:
    """Takes a session because sign-in now asks the database a question before it does
    anything: is this number allowed in at all. The check lives here rather than in the
    router so there is exactly one door, and no way to open it without passing the gate.

    `language` is what the caller's client is reading in, not an account setting:
    nobody is signed in at this point, and the only place the preference exists yet is
    the browser. It is an unauthenticated caller's string, bounded only in length, and
    it stays that way on purpose: a language we do not ship must fall back to English
    (`build_code_sms`), never 422 the request. Refusing to send a code because of the
    language tag would lock someone out over a word. Treat it as a lookup key and
    nothing else — never index a dict with it directly, never put it in a message.

    ponytail: on a borrowed device the SMS comes in that device's language. Reading it
    off the account instead would mean a user lookup on an unauthenticated endpoint,
    which is a worse trade than a rare wrong-language SMS.
    """
    phone = normalize_phone(phone)
    if not await allowlist.is_allowed(session, phone):
        raise NoAccessError("this number has no access")

    sends = await _count(_sends_key(phone), _SEND_WINDOW_SECONDS)
    if sends > _MAX_SENDS:
        raise RateLimitError("too many code requests, try again later")

    demo = settings.demo_verification_code
    if demo:
        # Logged on every request, not once at startup: this is an authentication
        # bypass, and it should be impossible to read these logs without noticing.
        logger.warning("DEMO MODE: issuing the fixed verification code to every caller")
    code = demo or "".join(secrets.choice("0123456789") for _ in range(_CODE_DIGITS))

    await redis_client.set(_code_key(phone), _hash_code(code), ex=_CODE_TTL_SECONDS)
    await redis_client.delete(_attempts_key(phone))
    try:
        await sender.send(phone, build_code_sms(code, language))
    except Exception:
        if demo:
            # The caller already knows the code, so a number the gateway refuses —
            # an unverified recipient on a Twilio trial — must not block sign-in.
            # Verified numbers still get a real SMS, so the live path stays visible.
            logger.warning("DEMO MODE: SMS delivery failed; sign-in continues anyway")
            return
        await redis_client.decr(_sends_key(phone))
        raise


async def verify_code(session: AsyncSession, phone: str, code: str) -> tuple[User, bool]:
    """Returns (user, is_new). Raises on expired/invalid/too-many-attempts.

    The allow-list is checked here too, and that is not belt-and-braces. A code lives
    ten minutes, so the two calls are ten minutes apart, and an admin can revoke a
    number in between — most sharply on the last day of someone's employment. Whoever
    holds a valid code must still be allowed in at the moment they use it.

    Asked before the code is *checked*, so a revoked number gets told the truth
    instead of being told its correct code is wrong — but only after we know a code
    was issued at all. That order is the whole point of this block.

    Refusing an unlisted number outright, the way `request_code` does, would answer
    "does this number belong to the company" to anyone who asks, with no code and no
    setup. Both endpoints would then be the same oracle, but this one is far cheaper:
    its per-IP limit is 30 per 10 minutes against 15 per hour, so probing here would
    run twelve times faster than the rate the decision to answer loudly was weighed
    at. A caller with no outstanding code learns nothing here now — listed
    or not, the answer is the same "code expired or not requested" — and the loud
    refusal stays where it is priced, in `request_code`.

    Nobody legitimate is affected: to be standing here you asked for a code minutes
    ago, so the code exists and the truthful refusal still reaches you.
    """
    phone = normalize_phone(phone)
    stored = await redis_client.get(_code_key(phone))
    if stored is None:
        raise AuthError("code expired or not requested")

    if not await allowlist.is_allowed(session, phone):
        raise NoAccessError("this number has no access")

    attempts = await _count(_attempts_key(phone), _CODE_TTL_SECONDS)
    if attempts > _MAX_VERIFY_ATTEMPTS:
        await redis_client.delete(_code_key(phone))
        raise RateLimitError("too many attempts, request a new code")

    if not hmac.compare_digest(stored, _hash_code(code)):
        raise AuthError("invalid code")

    await redis_client.delete(_code_key(phone))
    await redis_client.delete(_attempts_key(phone))

    user = await _user_by_phone(session, phone)
    if user is not None:
        _refuse_if_banned(user)
        return user, False

    try:
        async with session.begin_nested():
            user = User(phone=phone, display_name="", reading_language=_DEFAULT_READING_LANGUAGE)
            session.add(user)
            await session.flush()
            await blocks.follow_number(session, user)
    except IntegrityError:
        user = await _user_by_phone(session, phone)
        if user is None:
            raise
        _refuse_if_banned(user)
        return user, False
    return user, True


def _refuse_if_banned(user: User) -> None:
    """Said only after the code has been proven right, so a wrong guess at someone's
    number never learns that the account behind it is banned."""
    if user.banned_at is not None:
        raise AccountBannedError("this account is banned")
