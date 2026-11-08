import datetime as dt

import jwt

from app.core.config import settings

SESSION_COOKIE = "verba_session"


WEB_SESSION_MINUTES = 7 * 24 * 60


def set_session_cookie(response, user_id: str, token_version: int) -> None:
    """Hand the browser a credential its own JavaScript cannot read.

    It mints its own token rather than reusing the one in the response body: the two
    now have different lifetimes, and a cookie whose `max-age` disagreed with the `exp`
    inside it would either expire while still valid or, worse, outlive it and log
    somebody out mid-click with no explanation.

    Same-site Lax, not Strict: every state-changing endpoint is a POST/PATCH/DELETE,
    which Lax never sends cross-site, while a plain link into the app still arrives
    signed in. Secure means a plaintext dev origin simply gets no cookie, and the web
    client falls back to a bearer token there — which is why this can be set
    unconditionally.
    """
    response.set_cookie(
        SESSION_COOKIE,
        create_access_token(user_id, token_version, expires_minutes=WEB_SESSION_MINUTES),
        max_age=WEB_SESSION_MINUTES * 60,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=True, samesite="lax")


def create_access_token(
    subject: str, token_version: int = 0, expires_minutes: int | None = None
) -> str:
    minutes = expires_minutes if expires_minutes is not None else settings.access_token_expire_minutes
    expire = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=minutes)
    payload = {"sub": subject, "ver": token_version, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["exp", "sub"]},
    )
