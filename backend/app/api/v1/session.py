from fastapi import APIRouter, Request, Response, status

from app.api.deps import CurrentUser, DbSession, RedisClient, client_ip, session_token
from app.core import rate_limit
from app.core.config import get_settings
from app.schemas.common import PROBLEM_RESPONSES
from app.schemas.user import SessionOut, SessionStart, UserOut, UserUpdate
from app.services.session_service import SessionService

router = APIRouter(tags=["session"], responses=PROBLEM_RESPONSES)


@router.post("/session")
async def start_session(
    request: Request,
    response: Response,
    session: DbSession,
    redis: RedisClient,
    body: SessionStart | None = None,
) -> SessionOut:
    """Resume the browser's guest session, or create a new guest if there is none.

    No login is needed: the session lives in an httpOnly cookie."""
    service = SessionService(session)
    user = await service.resolve(session_token(request))
    if user is not None:
        return SessionOut(user=UserOut.model_validate(user), created=False)

    settings = get_settings()
    await rate_limit.hit(
        redis,
        f"session:{client_ip(request)}",
        settings.rate_limit_sessions_per_ip_per_hour,
        3600,
        "Too many new sessions from this network. Try again later.",
    )
    new = await service.create_guest(
        timezone=body.timezone if body else None, user_agent=request.headers.get("user-agent")
    )
    response.set_cookie(
        settings.session_cookie_name,
        new.token,
        expires=new.expires_at,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )
    response.status_code = status.HTTP_201_CREATED
    return SessionOut(user=UserOut.model_validate(new.user), created=True)


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def end_session(request: Request, response: Response, session: DbSession) -> None:
    """Forget this browser's session. A new guest is created on the next visit."""
    await SessionService(session).revoke(session_token(request))
    response.delete_cookie(get_settings().session_cookie_name, path="/")


@router.get("/me")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me")
async def update_me(body: UserUpdate, user: CurrentUser, session: DbSession) -> UserOut:
    updated = await SessionService(session).update_profile(user, body)
    return UserOut.model_validate(updated)
