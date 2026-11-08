import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.redis import redis_client
from app.services import allowlist
from app.services.phone_auth import _code_key, request_code, verify_code

_DEMO = "111111"


class _Sender:
    def __init__(self, fail: bool = False):
        self.sent: list[str] = []
        self.fail = fail

    async def send(self, phone: str, message: str) -> None:
        if self.fail:
            raise RuntimeError("gateway refused this recipient")
        self.sent.append(message)


_counter = iter(range(2000, 9999))


def _phone() -> str:
    return f"+1415777{next(_counter)}"


async def _issue(session, phone, sender, language=None):
    await allowlist.add(session, phone, None, None)
    await request_code(session, phone, sender, language)


async def _stored_matches(phone: str, code: str) -> bool:
    from app.services.phone_auth import _hash_code

    return await redis_client.get(_code_key(phone)) == _hash_code(code)


async def test_off_by_default_the_code_is_random(session, monkeypatch):
    monkeypatch.setattr(settings, "demo_verification_code", "")
    a, b = _phone(), _phone()
    await _issue(session, a, _Sender())
    await _issue(session, b, _Sender())
    assert not await _stored_matches(a, _DEMO)
    assert await redis_client.get(_code_key(a)) != await redis_client.get(_code_key(b))


async def test_on_it_issues_the_configured_code(session, monkeypatch):
    monkeypatch.setattr(settings, "demo_verification_code", _DEMO)
    phone = _phone()
    await _issue(session, phone, _Sender())
    assert await _stored_matches(phone, _DEMO)


async def test_the_sms_still_goes_out_so_a_real_number_sees_the_real_path(session, monkeypatch):
    monkeypatch.setattr(settings, "demo_verification_code", _DEMO)
    sender = _Sender()
    await _issue(session, _phone(), sender)
    assert _DEMO in sender.sent[-1]


async def test_a_gateway_refusal_no_longer_blocks_sign_in(session, monkeypatch):
    """A Twilio trial refuses unverified recipients. In demo mode the caller
    already knows the code, so that refusal must not deny them an account."""
    monkeypatch.setattr(settings, "demo_verification_code", _DEMO)
    phone = _phone()
    await _issue(session, phone, _Sender(fail=True))
    assert await _stored_matches(phone, _DEMO), "the code must still be usable"


async def test_without_demo_mode_a_gateway_refusal_still_propagates(session, monkeypatch):
    monkeypatch.setattr(settings, "demo_verification_code", "")
    with pytest.raises(RuntimeError):
        await _issue(session, _phone(), _Sender(fail=True))


async def test_a_wrong_code_is_still_rejected_in_demo_mode(session, monkeypatch):
    """Fixed does not mean unchecked."""
    from app.core.errors import AuthError

    monkeypatch.setattr(settings, "demo_verification_code", _DEMO)
    phone = _phone()
    await _issue(session, phone, _Sender())
    with pytest.raises(AuthError):
        await verify_code(session, phone, "222222")


async def test_the_code_is_still_single_use_in_demo_mode(session, monkeypatch):
    from app.core.errors import AuthError

    monkeypatch.setattr(settings, "demo_verification_code", _DEMO)
    phone = _phone()
    await _issue(session, phone, _Sender())
    await verify_code(session, phone, _DEMO)
    with pytest.raises(AuthError):
        await verify_code(session, phone, _DEMO)


async def test_it_is_never_stored_in_the_clear(session, monkeypatch):
    """Redis holds an HMAC, same as a random code. A dump of the instance must
    not hand someone the code."""
    monkeypatch.setattr(settings, "demo_verification_code", _DEMO)
    phone = _phone()
    await _issue(session, phone, _Sender())
    assert await redis_client.get(_code_key(phone)) != _DEMO


_BASE = dict(
    database_url="postgresql+asyncpg://u:p@localhost/db",
    redis_url="redis://localhost:6379/0",
)


@pytest.mark.parametrize("bad", ["1111", "abcdef", "1111111", "11111a", " 111111"])
def test_a_code_the_client_cannot_type_is_refused(bad):
    """The client's input takes six digits. Anything else would leave sign-in
    impossible with no error until someone tried it."""
    with pytest.raises(ValidationError, match="exactly 6 digits"):
        Settings(demo_verification_code=bad, **_BASE)


def test_empty_is_valid_and_means_off():
    assert Settings(demo_verification_code="", **_BASE).demo_verification_code == ""
