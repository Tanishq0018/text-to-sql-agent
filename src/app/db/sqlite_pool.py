import asyncio
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

_UUID_DEFAULT = (
    "DEFAULT ("
    "lower(hex(randomblob(4))) || '-' || "
    "lower(hex(randomblob(2))) || '-4' || "
    "substr(lower(hex(randomblob(2))),2) || '-' || "
    "substr('89ab',abs(random()) % 4 + 1, 1) || "
    "substr(lower(hex(randomblob(2))),2) || '-' || "
    "lower(hex(randomblob(6)))"
    ")"
)


def _translate_sql(sql: str) -> str:
    """Translate PostgreSQL-flavored SQL used in this app into SQLite SQL."""
    # DDL translations
    translated = sql.replace(
        "UUID PRIMARY KEY DEFAULT gen_random_uuid()",
        f"TEXT PRIMARY KEY {_UUID_DEFAULT}",
    )
    translated = translated.replace(
        "TIMESTAMPTZ NOT NULL DEFAULT now()",
        "TEXT NOT NULL DEFAULT (datetime('now'))",
    )
    translated = re.sub(r"\bUUID\b", "TEXT", translated)
    translated = re.sub(r"\bVARCHAR\(\d+\)", "TEXT", translated)
    translated = re.sub(r"\bBOOLEAN\b", "INTEGER", translated)

    # Query translations (usage.py)
    translated = translated.replace(
        "date_trunc('day', created_at)::date",
        "date(created_at)",
    )
    translated = translated.replace(
        "now() - make_interval(days => %s)",
        "datetime('now', '-' || %s || ' days')",
    )
    translated = translated.replace(
        "date_trunc('month', now())",
        "datetime('now', 'start of month')",
    )

    # Parameter placeholder translation
    translated = translated.replace("%s", "?")
    return translated


class SqliteAsyncCursor:
    """Minimal async wrapper around sqlite3.Cursor."""

    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows
        self._idx = 0

    async def fetchone(self) -> tuple[Any, ...] | None:
        if self._idx < len(self._rows):
            row = self._rows[self._idx]
            self._idx += 1
            return row
        return None

    async def fetchall(self) -> list[tuple[Any, ...]]:
        remaining = self._rows[self._idx :]
        self._idx = len(self._rows)
        return remaining


class SqliteAsyncConnection:
    """Minimal async wrapper around sqlite3.Connection matching psycopg's API."""

    def __init__(self, conn: sqlite3.Connection, lock: asyncio.Lock) -> None:
        self._conn = conn
        self._lock = lock
        self._in_tx = False

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator["SqliteAsyncConnection"]:
        self._in_tx = True
        try:
            yield self
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        finally:
            self._in_tx = False

    async def execute(
        self, query: str, params: tuple[Any, ...] | list[Any] | None = None
    ) -> SqliteAsyncCursor:
        sql = _translate_sql(query)
        async with self._lock:
            if not params and ";" in sql.strip().rstrip(";"):
                self._conn.executescript(sql)
                rows: list[tuple[Any, ...]] = []
            else:
                cur = self._conn.execute(sql, tuple(params) if params else ())
                rows = cur.fetchall() if cur.description else []
            if not self._in_tx:
                self._conn.commit()
            return SqliteAsyncCursor(rows)


class SqliteAsyncConnectionPool:
    """Drop-in replacement for psycopg_pool.AsyncConnectionPool backed by SQLite."""

    def __init__(self, db_path: str | Path = "data/app.db") -> None:
        self.db_path = Path(db_path)
        self._conn: sqlite3.Connection | None = None
        self._lock = asyncio.Lock()

    async def open(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
        )
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._conn.execute("PRAGMA journal_mode = WAL;")

    async def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[SqliteAsyncConnection]:
        if self._conn is None:
            await self.open()
        assert self._conn is not None
        yield SqliteAsyncConnection(self._conn, self._lock)
