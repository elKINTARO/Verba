from typing import Sequence
from urllib.parse import quote

from app.core.errors import NotFoundError


class MemoryStore:
    """The whole interface, in a dict. For tests and for local development.

    `signed_url` deliberately does not check that the key exists, because the real
    one cannot: presigning is arithmetic over a string, with no call to the store. A
    fake that answered "no such object" would let a test pass on a path that fails in
    production.

    The scheme is `memory://` rather than `http://` so that anything which actually
    tries to fetch it fails loudly instead of quietly reaching the wrong host.
    """

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    async def get(self, key: str) -> bytes:
        if key not in self.objects:
            raise NotFoundError("no such stored object")
        return self.objects[key][0]

    def signed_url(self, key: str, expires_seconds: int, disposition: str | None = None) -> str:
        link = f"memory://{key}?expires={expires_seconds}"
        if disposition:
            link += f"&disposition={quote(disposition, safe='')}"
        return link

    async def delete(self, keys: Sequence[str]) -> None:
        for key in keys:
            self.objects.pop(key, None)
