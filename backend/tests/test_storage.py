import ast
import datetime as dt
from pathlib import Path

import pytest

from app.services.storage.base import ObjectStore
from app.services.storage.factory import create_object_store
from app.services.storage.providers import sigv4
from app.services.storage.providers.memory import MemoryStore
from app.services.storage.providers.r2 import R2Store

ACCESS_KEY = "AKIAIOSFODNN7EXAMPLE"
SECRET_KEY = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"
REGION = "auto"
NOW = dt.datetime(2026, 8, 21, 12, 34, 56, tzinfo=dt.timezone.utc)
# "mova" is a test vector, not branding: the bucket is part of the path that gets signed,
# and the expected signatures below were computed for exactly this URL.
URL = "https://acct123.r2.cloudflarestorage.com/mova/att/9f1c/8b2e.jpg"
BODY = b"the bytes of a small photo"

PUT_AUTHORIZATION = (
    "AWS4-HMAC-SHA256 "
    "Credential=AKIAIOSFODNN7EXAMPLE/20260821/auto/s3/aws4_request, "
    "SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date, "
    "Signature=a914d4c3d060ef8353820bd8cb5ea960bc55427e285e0d8144f91b94257a4d0a"
)
DELETE_AUTHORIZATION = (
    "AWS4-HMAC-SHA256 "
    "Credential=AKIAIOSFODNN7EXAMPLE/20260821/auto/s3/aws4_request, "
    "SignedHeaders=host;x-amz-content-sha256;x-amz-date, "
    "Signature=dc6ffa441aee6396d059ae24d8144ed344e801b388177a0add239f9818917586"
)
PRESIGNED_SIGNATURE = "008e6121b9e86f607996ae119c61aeb2193dd77d67e9d927a28a9ed11ab3e96b"


def test_an_upload_is_signed_the_way_aws_signs_it():
    headers = sigv4.sign_request(
        method="PUT",
        url=URL,
        payload=BODY,
        access_key=ACCESS_KEY,
        secret_key=SECRET_KEY,
        region=REGION,
        content_type="image/jpeg",
        now=NOW,
    )

    assert headers["Authorization"] == PUT_AUTHORIZATION
    assert headers["x-amz-date"] == "20260821T123456Z"
    assert headers["x-amz-content-sha256"] == sigv4._sha256(BODY)
    assert "host" not in headers


def test_a_delete_is_signed_the_way_aws_signs_it():
    headers = sigv4.sign_request(
        method="DELETE",
        url=URL,
        payload=b"",
        access_key=ACCESS_KEY,
        secret_key=SECRET_KEY,
        region=REGION,
        now=NOW,
    )

    assert headers["Authorization"] == DELETE_AUTHORIZATION
    assert "content-type" not in headers


def test_a_presigned_link_is_signed_the_way_aws_signs_it():
    url = sigv4.presign_url(
        url=URL,
        expires_seconds=600,
        access_key=ACCESS_KEY,
        secret_key=SECRET_KEY,
        region=REGION,
        now=NOW,
    )

    assert url.startswith(f"{URL}?")
    assert f"X-Amz-Signature={PRESIGNED_SIGNATURE}" in url
    assert "X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20260821%2Fauto%2Fs3%2Faws4_request" in url


def test_the_expiry_is_part_of_what_is_signed():
    short = sigv4.presign_url(
        url=URL,
        expires_seconds=600,
        access_key=ACCESS_KEY,
        secret_key=SECRET_KEY,
        region=REGION,
        now=NOW,
    )
    long = sigv4.presign_url(
        url=URL,
        expires_seconds=86400,
        access_key=ACCESS_KEY,
        secret_key=SECRET_KEY,
        region=REGION,
        now=NOW,
    )

    assert short.split("X-Amz-Signature=")[1] != long.split("X-Amz-Signature=")[1]


def test_the_signing_key_is_useless_outside_its_day_and_region():
    base = sigv4.signing_key(SECRET_KEY, "20260821", "auto", "s3")

    assert base != sigv4.signing_key(SECRET_KEY, "20260822", "auto", "s3")
    assert base != sigv4.signing_key(SECRET_KEY, "20260821", "us-east-1", "s3")
    assert base != sigv4.signing_key(SECRET_KEY, "20260821", "auto", "iam")


def test_both_providers_satisfy_the_interface():
    assert isinstance(MemoryStore(), ObjectStore)
    assert isinstance(R2Store("acct", "key", "secret", "bucket"), ObjectStore)


async def test_the_memory_store_round_trips_a_file():
    store = MemoryStore()

    await store.put("att/one.jpg", BODY, "image/jpeg")

    assert store.objects["att/one.jpg"] == (BODY, "image/jpeg")
    await store.delete(["att/one.jpg"])
    assert store.objects == {}


async def test_deleting_what_is_already_gone_is_not_an_error():
    store = MemoryStore()

    await store.delete(["never-existed"])
    await store.delete([])


def test_signing_a_link_does_not_ask_whether_the_file_exists():
    assert MemoryStore().signed_url("nothing/here.jpg", 600)


def test_no_store_without_a_provider():
    with pytest.raises(ValueError, match="attachments are disabled"):
        create_object_store("")


def test_unknown_provider_is_refused():
    with pytest.raises(ValueError, match="unknown storage provider"):
        create_object_store("nope")


def test_r2_names_every_credential_it_is_missing(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "r2_account_id", "acct")
    monkeypatch.setattr(settings, "r2_access_key_id", "")
    monkeypatch.setattr(settings, "r2_secret_access_key", "")
    monkeypatch.setattr(settings, "r2_bucket", "verba")

    with pytest.raises(ValueError) as failure:
        create_object_store("r2")

    message = str(failure.value)
    assert "R2_ACCESS_KEY_ID" in message and "R2_SECRET_ACCESS_KEY" in message
    assert "R2_ACCOUNT_ID" not in message
    assert "acct" not in message


def test_a_bucket_under_a_jurisdiction_answers_on_its_own_host():
    plain = R2Store("acct", ACCESS_KEY, SECRET_KEY, "verba")
    european = R2Store("acct", ACCESS_KEY, SECRET_KEY, "verba", "eu")

    assert "https://acct.r2.cloudflarestorage.com/verba/" in plain.signed_url("att/x.jpg", 60)
    assert "https://acct.eu.r2.cloudflarestorage.com/verba/" in european.signed_url("att/x.jpg", 60)


def test_the_signature_follows_the_host_it_was_made_for():
    plain = R2Store("acct", ACCESS_KEY, SECRET_KEY, "verba").signed_url("att/x.jpg", 60)
    european = R2Store("acct", ACCESS_KEY, SECRET_KEY, "verba", "eu").signed_url("att/x.jpg", 60)

    assert plain.split("X-Amz-Signature=")[1] != european.split("X-Amz-Signature=")[1]


def test_the_jurisdiction_reaches_the_store_it_was_configured_for(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "r2_account_id", "acct")
    monkeypatch.setattr(settings, "r2_access_key_id", ACCESS_KEY)
    monkeypatch.setattr(settings, "r2_secret_access_key", SECRET_KEY)
    monkeypatch.setattr(settings, "r2_bucket", "verba")
    monkeypatch.setattr(settings, "r2_jurisdiction", "eu")

    store = create_object_store("r2")

    assert "acct.eu.r2.cloudflarestorage.com" in store.signed_url("att/x.jpg", 60)


def test_the_origin_the_browser_is_sent_to_is_the_one_the_store_signs(monkeypatch):
    from app.core.config import settings
    from app.services.storage.factory import public_origin

    monkeypatch.setattr(settings, "storage_provider", "r2")
    monkeypatch.setattr(settings, "r2_account_id", "acct")
    monkeypatch.setattr(settings, "r2_jurisdiction", "eu")

    signed = R2Store("acct", ACCESS_KEY, SECRET_KEY, "verba", "eu").signed_url("att/x.jpg", 60)

    assert public_origin() == "https://acct.eu.r2.cloudflarestorage.com"
    assert signed.startswith(public_origin())


def test_a_bucket_with_no_jurisdiction_is_named_just_as_exactly(monkeypatch):
    from app.core.config import settings
    from app.services.storage.factory import public_origin

    monkeypatch.setattr(settings, "storage_provider", "r2")
    monkeypatch.setattr(settings, "r2_account_id", "acct")
    monkeypatch.setattr(settings, "r2_jurisdiction", "")

    assert public_origin() == "https://acct.r2.cloudflarestorage.com"


def test_a_memory_store_sends_the_browser_nowhere(monkeypatch):
    from app.core.config import settings
    from app.services.storage.factory import public_origin

    monkeypatch.setattr(settings, "storage_provider", "memory")

    assert public_origin() is None


def test_memory_provider_is_reachable_by_name():
    assert isinstance(create_object_store("memory"), MemoryStore)


def test_no_module_outside_the_package_reaches_for_a_provider():
    app_root = Path(__file__).resolve().parents[1] / "app"
    package = app_root / "services" / "storage"
    offenders = []

    for path in app_root.rglob("*.py"):
        if package in path.parents or path == package:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.startswith("app.services.storage.providers"):
                    offenders.append(f"{path.name}: from {node.module}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("app.services.storage.providers"):
                        offenders.append(f"{path.name}: import {alias.name}")

    assert offenders == []


def test_a_key_that_needs_encoding_is_signed_the_way_aws_signs_it():
    url = "https://acct.r2.cloudflarestorage.com/mova/att/a%20b/%D0%97.jpg"  # see URL above

    signed = sigv4.presign_url(
        url=url,
        expires_seconds=600,
        access_key=ACCESS_KEY,
        secret_key=SECRET_KEY,
        region=REGION,
        now=NOW,
    )

    assert signed.split("X-Amz-Signature=")[1] == (
        "63f8438d3d77003a4aa911b6b50b49a6f5e458bd400586b0b1f07bb6e628c730"
    )
