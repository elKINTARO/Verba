from functools import lru_cache

from app.core.config import settings
from app.services.storage.base import ObjectStore
from app.services.storage.providers.memory import MemoryStore
from app.services.storage.providers.r2 import R2Store, bucket_host


def create_object_store(name: str | None = None) -> ObjectStore:
    """The one place a provider is chosen. Same shape as `create_sms_sender`.

    An empty `STORAGE_PROVIDER` is not a default to fall back from — it means
    attachments are switched off, and asking for a store is then a programming error
    rather than a configuration one. Callers check first; this refuses loudly so the
    check cannot be forgotten silently.
    """
    provider = (settings.storage_provider if name is None else name).lower()
    if not provider:
        raise ValueError("STORAGE_PROVIDER is empty: attachments are disabled")
    if provider == "memory":
        return MemoryStore()
    if provider == "r2":
        missing = [
            field
            for field, value in (
                ("R2_ACCOUNT_ID", settings.r2_account_id),
                ("R2_ACCESS_KEY_ID", settings.r2_access_key_id),
                ("R2_SECRET_ACCESS_KEY", settings.r2_secret_access_key),
                ("R2_BUCKET", settings.r2_bucket),
            )
            if not value
        ]
        if missing:
            raise ValueError(f"STORAGE_PROVIDER=r2 needs {', '.join(missing)}")
        return R2Store(
            settings.r2_account_id,
            settings.r2_access_key_id,
            settings.r2_secret_access_key,
            settings.r2_bucket,
            settings.r2_jurisdiction,
        )
    raise ValueError(f"unknown storage provider: {provider!r}")


def public_origin() -> str | None:
    """The origin a signed link sends a browser to, or None when nothing is stored away.

    Asked by the web client's CSP: a photo is fetched from our own URL and answered with
    a 302, and the policy is checked against where the browser ends up. Answered here
    rather than by importing a provider, because which host that is is exactly the kind
    of thing the rest of the app must not know — `test_storage` enforces that boundary.

    `memory` has no origin: it hands bytes back from this process, and there is nowhere
    else for the browser to go.
    """
    if settings.storage_provider.lower() != "r2" or not settings.r2_account_id:
        return None
    return f"https://{bucket_host(settings.r2_account_id, settings.r2_jurisdiction)}"


@lru_cache(maxsize=1)
def object_store() -> ObjectStore:
    """One store for the process, not one per request.

    The R2 store holds no connection — it signs a request and hands it to a fresh
    httpx client — so a singleton buys little there. It matters for `memory`, which
    IS its own contents: rebuilt per call, every upload would land in a store nobody
    ever reads again.

    Here rather than in `api/deps` because the reaper is not a request. It runs on the
    worker half, which has no routers at all, and reaching into the API's dependency
    module for it would make the worker import the whole request layer to delete a
    file.
    """
    return create_object_store()
