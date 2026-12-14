"""PostgreSQL checkpointer for LangGraph (resumable per-conversation workflow state).

Its tables (checkpoints, checkpoint_blobs, checkpoint_writes, checkpoint_migrations) are
created and migrated by LangGraph itself and are excluded from Alembic."""

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


def psycopg_url(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def open_checkpointer(
    database_url: str, timeout_seconds: float = 5.0
) -> tuple[AsyncPostgresSaver, AsyncConnectionPool]:
    pool = AsyncConnectionPool(
        psycopg_url(database_url),
        min_size=1,
        max_size=10,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    try:
        await pool.open(wait=True, timeout=timeout_seconds)
        saver = AsyncPostgresSaver(pool)  # type: ignore[arg-type]
        await saver.setup()
    except BaseException:
        await pool.close()
        raise
    return saver, pool
