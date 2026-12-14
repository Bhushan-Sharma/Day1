from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import SessionRequiredError
from app.db.models import User
from app.db.redis import get_redis
from app.db.session import get_db_session
from app.llm.gateway import LLMGateway, get_llm_gateway
from app.services.session_service import SessionService

DbSession = Annotated[AsyncSession, Depends(get_db_session)]
RedisClient = Annotated[Redis, Depends(get_redis)]
Gateway = Annotated[LLMGateway, Depends(get_llm_gateway)]


def session_token(request: Request) -> str | None:
    return request.cookies.get(get_settings().session_cookie_name)


async def get_current_user(request: Request, session: DbSession) -> User:
    user = await SessionService(session).resolve(session_token(request))
    if user is None:
        raise SessionRequiredError("Start a session with POST /api/v1/session.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def client_ip(request: Request) -> str:
    # Behind a reverse proxy, run uvicorn with --proxy-headers so this is the real client IP.
    return request.client.host if request.client else "unknown"
