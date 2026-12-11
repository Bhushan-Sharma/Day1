from contextlib import asynccontextmanager

from app.database.session import init_db


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield
