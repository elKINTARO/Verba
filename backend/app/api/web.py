"""Serve the exported web client from the API itself.

One origin for the whole demo. That is not tidiness: the demo runs behind an
ephemeral tunnel whose URL changes on every restart, and a separately hosted
client has to bake that URL in — so every restart meant rebuilding and
redistributing the client. Served from here, the page reads its own origin and a
new tunnel URL costs nothing. CORS stops applying at the same time.

Off unless WEB_DIST_DIR points at a real directory, so tests and API-only
deployments are untouched.
"""

import logging
import re
from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles

from app.core.config import settings
from app.services.storage.factory import public_origin as storage_origin

logger = logging.getLogger(__name__)

def _media_sources() -> str:
    """`_image_sources` without `data:`: a recording is never inlined into the page."""
    return " ".join(source for source in _image_sources().split() if source != "data:")


def _image_sources() -> str:
    """Everywhere a picture in this app legitimately comes from.

    Used for `media-src` as well: a voice message is fetched the same way — our URL, a
    302, the bucket — and without `media-src` the browser falls back to `default-src
    'self'` and blocks the recording while the network tab shows a normal redirect.

    The store is named because a photo is fetched from our own URL and answered with a
    302: the browser ends up at the bucket, and the policy is checked against where it
    ends up, not where it started. Left out, every photo in the browser is blocked while
    the network tab shows a perfectly ordinary redirect.

    The account id travels in the header this way, which is no new exposure — it is
    already in every signed link the page loads.
    """
    sources = ["'self'", "data:", "blob:"]
    origin = storage_origin()
    if origin:
        sources.append(origin)
    return " ".join(sources)


def _connect_sources(host: str | None) -> str:
    """Everywhere this page is allowed to open a connection to.

    The socket has to be named by hand. `'self'` does not reliably cover `ws:`/`wss:` —
    MDN says so outright, and the CSP working group has had the issue open for years
    (w3c/webappsec-csp#7). The chat runs entirely over that socket, so a policy that
    only says `'self'` leaves a client that loads, signs in, shows history, uploads a
    file — and cannot send a word, saying only "no connection".

    Taken from the request rather than configured, because the host we are answering on
    IS the page's own origin, which is exactly what may be reached. That holds on
    localhost, on Render and on a custom domain with nothing to keep in step.

    Both schemes are named because the same build serves plain http in local
    development. It costs nothing: a browser refuses `ws:` from an https page as mixed
    content, whatever the policy says.
    """
    sources = ["'self'", "data:", "blob:"]
    if host:
        sources += [f"ws://{host}", f"wss://{host}"]
    return " ".join(sources)


def _csp_for(host: str | None) -> str:
    return "; ".join(
        (
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self' 'unsafe-inline'",
            f"img-src {_image_sources()}",
            f"media-src {_media_sources()}",
            "font-src 'self' data:",
            f"connect-src {_connect_sources(host)}",
            "base-uri 'none'",
            "form-action 'none'",
            "frame-ancestors 'none'",
            "object-src 'none'",
        )
    )

_HSTS = "max-age=31536000"

API_SECURITY_HEADERS = {
    "Strict-Transport-Security": _HSTS,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}

_HOST = re.compile(r"^[A-Za-z0-9.\-]+(:[0-9]{1,5})?$|^\[[0-9A-Fa-f:.]+\](:[0-9]{1,5})?$")


def _host_of(scope) -> str | None:
    for name, value in scope.get("headers", ()):
        if name == b"host":
            host = value.decode("latin-1")
            return host if _HOST.fullmatch(host) else None
    return None


class SpaStaticFiles(StaticFiles):
    """Static files, except an unknown path returns index.html.

    Expo Router builds a single-page app: `/chat/<uuid>` is a client-side route
    with no file behind it, so a plain static server 404s on reload or on a link
    opened directly — which is exactly how someone opens a chat from a banner.
    """

    async def get_response(self, path: str, scope):
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or path == "api" or path.startswith("api/"):
                raise
            response = await super().get_response("index.html", scope)
        if settings.web_csp_enabled:
            response.headers.update(API_SECURITY_HEADERS)
            response.headers["Content-Security-Policy"] = _csp_for(_host_of(scope))
        return response


def mount_web_client(app: FastAPI, dist_dir: str) -> None:
    """Mount the built client at /. Must run AFTER every router is included:
    Starlette matches in registration order, so a mount at / added first would
    swallow the API."""
    if not dist_dir:
        return
    directory = Path(dist_dir)
    if not (directory / "index.html").is_file():
        logger.warning("WEB_DIST_DIR=%s has no index.html; not serving a web client", dist_dir)
        return
    app.mount("/", SpaStaticFiles(directory=directory, html=True), name="web")
    logger.info("serving the web client from %s", directory)
