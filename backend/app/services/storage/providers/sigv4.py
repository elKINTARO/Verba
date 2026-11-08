"""AWS Signature Version 4 — the small corner of it an object store needs.

Written out rather than pulled in with boto3, for exactly the reason
`services/sms/providers/twilio.py` speaks to the REST API instead of the `twilio`
package: botocore's client is synchronous, and this runs inside the request path,
where a blocking HTTP call stalls the event loop for every other connection on the
process. Wrapping it in a thread would work, but it is a hundred megabytes of
dependency and a thread per upload to avoid writing the HMAC ladder below.

What is here covers PUT, DELETE and presigned GET on a single object. Not here, and
deliberately: multipart upload, bucket listing, chunked payloads, session tokens.
The day any of those is needed, this file is the wrong tool and boto3 behind
`R2Store` is the right one — nothing outside `services/storage/` would notice.

Every function takes `now` so a test can pin it. AWS ties the signature to the
minute, so an unpinned clock makes any golden value untestable.
"""

import datetime as dt
import hashlib
import hmac
from urllib.parse import quote, urlsplit

ALGORITHM = "AWS4-HMAC-SHA256"

UNSIGNED_PAYLOAD = "UNSIGNED-PAYLOAD"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sign(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode(), hashlib.sha256).digest()


def signing_key(secret_key: str, date: str, region: str, service: str) -> bytes:
    """The four-step ladder AWS derives a per-day, per-region, per-service key with.

    The point of it is that the key actually used to sign is worthless anywhere else:
    it expires with the day and cannot be replayed against another region or service.
    """
    key = _sign(f"AWS4{secret_key}".encode(), date)
    key = _sign(key, region)
    key = _sign(key, service)
    return _sign(key, "aws4_request")


def _canonical_path(path: str) -> str:
    """The path exactly as it will be sent, not re-encoded.

    A URL's path is already percent-encoded — that is what makes it a URL. Encoding
    it again turns the `%20` in "a b.jpg" into `%2520`, so the signature covers a
    path the HTTP client never sends and the store rejects every such link. Verified
    against botocore on a key with a space and Cyrillic in it: re-encoding here made
    the two disagree, this does not.

    Unreachable with today's keys, which are hex and an extension. It is fixed
    because the day a key is built from anything else, the failure would be every
    upload at once with nothing in the code pointing at why.
    """
    return path or "/"


def _canonical_query(params: dict[str, str]) -> str:
    return "&".join(
        f"{quote(name, safe='~')}={quote(value, safe='~')}" for name, value in sorted(params.items())
    )


def _stamps(now: dt.datetime | None) -> tuple[str, str]:
    moment = now or dt.datetime.now(dt.timezone.utc)
    amz_date = moment.strftime("%Y%m%dT%H%M%SZ")
    return amz_date, amz_date[:8]


def _signature(
    canonical_request: str,
    *,
    amz_date: str,
    scope: str,
    secret_key: str,
    date: str,
    region: str,
    service: str,
) -> str:
    to_sign = "\n".join([ALGORITHM, amz_date, scope, _sha256(canonical_request.encode())])
    key = signing_key(secret_key, date, region, service)
    return hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()


def sign_request(
    *,
    method: str,
    url: str,
    payload: bytes,
    access_key: str,
    secret_key: str,
    region: str,
    service: str = "s3",
    content_type: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, str]:
    """Headers that turn an anonymous request into a signed one.

    `host` is signed but not returned: the HTTP client sets it from the URL, and
    returning it as well would let the two disagree.
    """
    amz_date, date = _stamps(now)
    parts = urlsplit(url)
    payload_hash = _sha256(payload)

    headers = {
        "host": parts.netloc,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if content_type:
        headers["content-type"] = content_type

    names = sorted(headers)
    signed_headers = ";".join(names)
    canonical_request = "\n".join(
        [
            method,
            _canonical_path(parts.path),
            parts.query,
            "".join(f"{name}:{headers[name].strip()}\n" for name in names),
            signed_headers,
            payload_hash,
        ]
    )
    scope = f"{date}/{region}/{service}/aws4_request"
    signature = _signature(
        canonical_request,
        amz_date=amz_date,
        scope=scope,
        secret_key=secret_key,
        date=date,
        region=region,
        service=service,
    )
    return {
        **{name: value for name, value in headers.items() if name != "host"},
        "Authorization": (
            f"{ALGORITHM} Credential={access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        ),
    }


def presign_url(
    *,
    url: str,
    expires_seconds: int,
    access_key: str,
    secret_key: str,
    region: str,
    service: str = "s3",
    method: str = "GET",
    extra_params: dict[str, str] | None = None,
    now: dt.datetime | None = None,
) -> str:
    """The same signature, carried in the query string instead of a header.

    That is the whole trick behind handing a link to a browser: an `<img>` tag cannot
    send an Authorization header, so the credential travels where the tag can carry
    it. Whoever holds the link can read the object until it expires, and no longer —
    so keep the expiry short and never log the result.
    """
    amz_date, date = _stamps(now)
    parts = urlsplit(url)
    scope = f"{date}/{region}/{service}/aws4_request"

    params = {
        **(extra_params or {}),
        "X-Amz-Algorithm": ALGORITHM,
        "X-Amz-Credential": f"{access_key}/{scope}",
        "X-Amz-Date": amz_date,
        "X-Amz-Expires": str(expires_seconds),
        "X-Amz-SignedHeaders": "host",
    }
    canonical_request = "\n".join(
        [
            method,
            _canonical_path(parts.path),
            _canonical_query(params),
            f"host:{parts.netloc}\n",
            "host",
            UNSIGNED_PAYLOAD,
        ]
    )
    signature = _signature(
        canonical_request,
        amz_date=amz_date,
        scope=scope,
        secret_key=secret_key,
        date=date,
        region=region,
        service=service,
    )
    return f"{url}?{_canonical_query(params)}&X-Amz-Signature={signature}"
