"""Create the end-to-end test database named in DATABASE_URL if it does not exist.

Used by the Playwright setup before `alembic upgrade head`. Refuses anything that is not
clearly a disposable E2E database."""

import asyncio
import os
import sys
from urllib.parse import urlparse

import asyncpg  # type: ignore[import-untyped]


async def main() -> int:
    url = urlparse(os.environ["DATABASE_URL"].replace("+asyncpg", ""))
    name = url.path.lstrip("/")
    if not name.endswith("_e2e"):
        print(f"refusing: {name!r} does not end with _e2e", file=sys.stderr)
        return 1
    conn = await asyncpg.connect(
        host=url.hostname,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        database="postgres",
    )
    try:
        if not await conn.fetchval("select 1 from pg_database where datname = $1", name):
            await conn.execute(f'create database "{name}"')
            print(f"created {name}")
    finally:
        await conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
