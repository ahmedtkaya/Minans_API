"""Bir SQL migration dosyasını .env'deki DATABASE_URL'e uygular.

Kullanım: python scripts/migrate.py db/migrations/<dosya>.sql
"""
from __future__ import annotations

import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import asyncpg  # noqa: E402

from app.config import settings  # noqa: E402


def asyncpg_dsn() -> str:
    return settings.normalized_database_url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Kullanım: python scripts/migrate.py <migration.sql>")
    sql_path = pathlib.Path(sys.argv[1])
    sql = sql_path.read_text(encoding="utf-8")

    conn = await asyncpg.connect(asyncpg_dsn())
    try:
        # Parametresiz execute simple-query protokolü kullanır; çok-ifadeli script çalışır.
        await conn.execute(sql)
        print(f"OK: {sql_path.name} uygulandı.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
