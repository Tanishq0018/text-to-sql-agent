import psycopg_pool

from app.config import Settings
from app.db.sqlite_pool import SqliteAsyncConnectionPool


def create_db_connection_pool(
    settings: Settings,
) -> psycopg_pool.AsyncConnectionPool | SqliteAsyncConnectionPool:
    if settings.db.backend == "sqlite":
        return SqliteAsyncConnectionPool(
            db_path=settings.db.sqlite_path
        )
    return psycopg_pool.AsyncConnectionPool(
        conninfo=settings.db.connection_string,
        open=False,
        min_size=settings.db.pool_min_size,
        max_size=settings.db.pool_max_size,
    )
