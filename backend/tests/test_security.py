import datetime as dt

import jwt
import pytest

from app.core.config import Settings, settings
from app.core.security import create_access_token, decode_access_token

_A_WEEK = 7 * 24 * 60


def test_jwt_round_trip():
    token = create_access_token("user-123", token_version=2)
    payload = decode_access_token(token)
    assert payload["sub"] == "user-123"
    assert payload["ver"] == 2


def test_expired_token_raises():
    token = create_access_token("user-123", expires_minutes=-1)
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_a_session_outlives_the_working_week_by_default():
    shipped = Settings.model_fields["access_token_expire_minutes"].default

    assert shipped > _A_WEEK


def test_the_token_expires_when_the_configured_lifetime_says():
    issued = dt.datetime.now(dt.timezone.utc)

    payload = decode_access_token(create_access_token("user-123"))

    lifetime = dt.datetime.fromtimestamp(payload["exp"], dt.timezone.utc) - issued
    expected = dt.timedelta(minutes=settings.access_token_expire_minutes)
    assert abs(lifetime - expected) < dt.timedelta(seconds=10)
