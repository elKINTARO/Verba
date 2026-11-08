import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

_BACKEND = Path(__file__).resolve().parent.parent / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

import app.models  # noqa: F401,E402  — importing registers every table on the metadata
from app.db.base import Base  # noqa: E402

TABLES = [t.name for t in Base.metadata.sorted_tables]

VERSION_TABLE = "alembic_version"


async def counts(conn) -> dict[str, int]:
    out = {}
    for table in TABLES:
        out[table] = (await conn.execute(text(f'select count(*) from "{table}"'))).scalar_one()
    return out


async def unknown_tables(conn) -> list[str]:
    rows = await conn.execute(text("select tablename from pg_tables where schemaname = 'public'"))
    return sorted({r[0] for r in rows} - set(TABLES) - {VERSION_TABLE})


async def purge(conn) -> None:
    await conn.execute(text("TRUNCATE TABLE " + ", ".join(f'"{t}"' for t in TABLES)))


async def run(url: str, commit: bool) -> int:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            database = (await conn.execute(text("select current_database()"))).scalar_one()
            try:
                revision = (
                    await conn.execute(text(f"select version_num from {VERSION_TABLE}"))
                ).scalar()
            except Exception:
                print("no alembic_version table — this database was never migrated")
                return 1
            before = await counts(conn)
            strays = await unknown_tables(conn)

        total = sum(before.values())
        print(f"database: {database}   migration: {revision}")
        for table, n in before.items():
            print(f"  {table:22} {n}")
        print(f"  {'TOTAL':22} {total}")
        for stray in strays:
            print(f"! {stray}: no model for this table — it will NOT be cleared")

        if not commit:
            print("\ndry run, nothing deleted. Add YES=1 to delete.")
            return 0
        if total == 0:
            print("\nalready empty, nothing to do")
            return 0

        async with engine.begin() as conn:
            await purge(conn)

        async with engine.connect() as conn:
            after = await counts(conn)
            still_migrated = (
                await conn.execute(text(f"select version_num from {VERSION_TABLE}"))
            ).scalar()

        left = {t: n for t, n in after.items() if n}
        if left or still_migrated != revision:
            print(f"\nPURGE INCOMPLETE — rows left: {left}, migration now: {still_migrated}")
            return 1
        print(f"\ndeleted {total} rows. Schema and migration {still_migrated} intact.")
        return 0
    finally:
        await engine.dispose()


def main() -> int:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        print("set DATABASE_URL")
        return 2
    return asyncio.run(run(url, "--yes" in sys.argv))


if __name__ == "__main__":
    sys.exit(main())
