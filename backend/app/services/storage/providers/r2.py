import logging
from typing import Sequence
from urllib.parse import quote

import httpx

from app.core.errors import NotFoundError
from app.services.storage.base import StorageUnavailableError
from app.services.storage.providers import sigv4

logger = logging.getLogger(__name__)

_REGION = "auto"

_UPLOAD_TIMEOUT_SECONDS = 60
_DELETE_TIMEOUT_SECONDS = 10


def bucket_host(account_id: str, jurisdiction: str = "") -> str:
    """Where the bucket answers.

    One function because two places need the same answer and must not drift: the store
    signs a request against this host, and the web client's CSP has to name it — an
    image is fetched from our own URL, but the 302 sends the browser here, and the
    policy is checked against where the browser actually ends up.
    """
    if jurisdiction:
        return f"{account_id}.{jurisdiction}.r2.cloudflarestorage.com"
    return f"{account_id}.r2.cloudflarestorage.com"


class R2Store:
    """Cloudflare R2 over its S3-compatible API, spoken directly.

    The account id is in the hostname, which is why no exception from here is ever
    allowed to escape carrying a URL — see `StorageUnavailableError`.
    """

    def __init__(
        self,
        account_id: str,
        access_key_id: str,
        secret_access_key: str,
        bucket: str,
        jurisdiction: str = "",
    ) -> None:
        self._root = f"https://{bucket_host(account_id, jurisdiction)}/{bucket}"
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key

    def _url(self, key: str) -> str:
        return f"{self._root}/{quote(key, safe='/')}"

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        url = self._url(key)
        headers = sigv4.sign_request(
            method="PUT",
            url=url,
            payload=data,
            access_key=self._access_key_id,
            secret_key=self._secret_access_key,
            region=_REGION,
            content_type=content_type,
        )
        try:
            async with httpx.AsyncClient(timeout=_UPLOAD_TIMEOUT_SECONDS) as client:
                response = await client.put(url, content=data, headers=headers)
        except Exception as exc:
            logger.error("object store unreachable: %s", type(exc).__name__)
            raise StorageUnavailableError("could not store the file") from None

        if response.is_success:
            return
        logger.error("object store refused a write: http=%s", response.status_code)
        raise StorageUnavailableError("could not store the file")

    async def get(self, key: str) -> bytes:
        """The object's bytes, for our own code. Never for answering a request.

        A missing object and an unreachable store are different answers on purpose:
        the first means the file is gone and the work should stop, the second means
        the work should be tried again later. Collapsing them would make a deleted
        attachment retry forever and a network blip give up at once.
        """
        url = self._url(key)
        headers = sigv4.sign_request(
            method="GET",
            url=url,
            payload=b"",
            access_key=self._access_key_id,
            secret_key=self._secret_access_key,
            region=_REGION,
        )
        try:
            async with httpx.AsyncClient(timeout=_UPLOAD_TIMEOUT_SECONDS) as client:
                response = await client.get(url, headers=headers)
        except Exception as exc:
            logger.error("object store unreachable: %s", type(exc).__name__)
            raise StorageUnavailableError("could not read the file") from None

        if response.status_code == 404:
            raise NotFoundError("no such stored object")
        if not response.is_success:
            logger.error("object store refused a read: http=%s", response.status_code)
            raise StorageUnavailableError("could not read the file")
        return response.content

    def signed_url(self, key: str, expires_seconds: int, disposition: str | None = None) -> str:
        return sigv4.presign_url(
            url=self._url(key),
            expires_seconds=expires_seconds,
            access_key=self._access_key_id,
            secret_key=self._secret_access_key,
            region=_REGION,
            extra_params=(
                {"response-content-disposition": disposition} if disposition else None
            ),
        )

    async def delete(self, keys: Sequence[str]) -> None:
        """One request per key.

        S3 has a batch delete, but it is a POST with an XML body and a Content-MD5
        header — a second serialisation format in this file to save round trips
        nobody is counting. The largest caller is account deletion, which is rare and
        already slow.

        ponytail: one DELETE per key; batch DeleteObjects if a real account ever has
        thousands of files.
        """
        if not keys:
            return
        try:
            async with httpx.AsyncClient(timeout=_DELETE_TIMEOUT_SECONDS) as client:
                for key in keys:
                    url = self._url(key)
                    headers = sigv4.sign_request(
                        method="DELETE",
                        url=url,
                        payload=b"",
                        access_key=self._access_key_id,
                        secret_key=self._secret_access_key,
                        region=_REGION,
                    )
                    response = await client.delete(url, headers=headers)
                    if not response.is_success and response.status_code != 404:
                        logger.error(
                            "object store refused a delete: http=%s", response.status_code
                        )
                        raise StorageUnavailableError("could not delete the file")
        except httpx.HTTPError as exc:
            logger.error("object store unreachable: %s", type(exc).__name__)
            raise StorageUnavailableError("could not delete the file") from None
