import asyncio
import inspect
import os
import sys
import time
from urllib.parse import parse_qs, urlsplit

import asyncpg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

URL = os.environ.get("DATABASE_URL", "")

_ASYNCPG_ARGS = set(inspect.signature(asyncpg.connect).parameters)
_DIALECT_ARGS = {"prepared_statement_cache_size"}
_LIBPQ_RENAMES = {"sslmode": "ssl"}


def complaints(url: str) -> list[str]:
    parts = urlsplit(url)
    found = []
    if "+asyncpg" not in parts.scheme:
        found.append("scheme must be postgresql+asyncpg:// — there is no sync driver here")
    for key in parse_qs(parts.query):
        if key in _ASYNCPG_ARGS or key in _DIALECT_ARGS:
            continue
        if key in _LIBPQ_RENAMES:
            found.append(f"replace {key}=... with {_LIBPQ_RENAMES[key]}=require")
        else:
            found.append(f"drop {key}=... — asyncpg has no such argument and will raise")
    if not parts.password:
        found.append("no password in the URL")
    if "-pooler" in (parts.hostname or ""):
        found.append(
            "this is the pooled endpoint: use the direct one for migrations, "
            "or add prepared_statement_cache_size=0 for the app"
        )
    return found


async def probe(url: str) -> int:
    engine = create_async_engine(url, pool_pre_ping=True)
    try:
        started = time.monotonic()
        async with engine.connect() as conn:
            server = (await conn.execute(text("select version()"))).scalar_one()
            print(f"connected in {(time.monotonic() - started) * 1000:.0f} ms")
            print("server:", server.split(" on ")[0])
            try:
                rev = (await conn.execute(text("select version_num from alembic_version"))).scalar()
                print("migrations: at", rev)
            except Exception:
                print("migrations: none applied yet — run `make migrate-remote`")
        return 0
    except Exception as exc:
        print(f"connection failed: {type(exc).__name__}")
        print(str(exc).splitlines()[0][:200])
        return 1
    finally:
        await engine.dispose()


def main() -> int:
    if not URL:
        print("set DATABASE_URL")
        return 2
    found = complaints(URL)
    for problem in found:
        print("!", problem)
    if found:
        print("fix the above first; not attempting a connection")
        return 1
    return asyncio.run(probe(URL))


if __name__ == "__main__":
    sys.exit(main())
