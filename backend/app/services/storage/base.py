from typing import Protocol, Sequence, runtime_checkable

from app.core.errors import AppError


class StorageUnavailableError(AppError):
    """The object store would not take the file, or would not answer at all.

    502, not 500: the request itself was fine, an upstream we depend on refused it.
    Providers raise this instead of letting the HTTP client's own exception escape —
    those carry the request URL, and for R2 the URL embeds the account id, which would
    then travel into the central handler and from there into Sentry.

    Same shape and same reasoning as `SmsDeliveryError`; if the reporting policy for
    5xx AppErrors is ever decided in one place, both belong to it.
    """

    status = 502
    code = "storage_unavailable"


@runtime_checkable
class ObjectStore(Protocol):
    """Put a file somewhere, read it back, hand out a temporary link, delete it.

    `signed_url` is how a **reader** gets bytes: they travel from the store to the
    phone without passing through us, which is what keeps a chat full of images off
    our own bandwidth. That was once the only way to read anything here, and the
    absence of `get` was written down as a rule.

    `get` exists because translating a document is the one job that needs the bytes
    **here**: a `.docx` has to be unzipped, read, rewritten and zipped again, and a
    link to it is no use to a worker doing that. It is for our own code on our own
    side, never for serving a file to somebody — anything answering a request still
    signs a URL.

    `signed_url` is the odd one out in being synchronous, and that is not an
    oversight: signing is HMAC over a string, with no network involved. Marking it
    `async` would promise an await point that does not exist.
    """

    async def put(self, key: str, data: bytes, content_type: str) -> None: ...

    async def get(self, key: str) -> bytes:
        """The stored bytes, or `NotFoundError` if there is no such object.

        The same error from every provider, so a caller never has to know which store
        it is talking to in order to tell "no such file" from "the store is down" —
        the first is work that should stop, the second is work that should be tried
        again.
        """
        ...

    def signed_url(self, key: str, expires_seconds: int, disposition: str | None = None) -> str:
        """`disposition` is the Content-Disposition the store should answer with.

        Built by the caller rather than assembled here: whether a file opens in place
        or is offered as a download, and under what name, is a decision about the
        product, and this module has no business knowing what a chat looks like.
        """
        ...

    async def delete(self, keys: Sequence[str]) -> None: ...
