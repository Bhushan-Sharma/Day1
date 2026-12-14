"""Guest sessions: there is no login. Each new browser gets a user and an opaque session
token (httpOnly cookie). Only the token's hash is stored."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import hash_token, new_session_token
from app.db.models import User, UserSession
from app.db.repositories.users import UserRepository, UserSessionRepository
from app.schemas.user import UserUpdate

log = get_logger(__name__)

# Avoid a DB write on every request: only bump last_seen_at when it is this stale.
_TOUCH_INTERVAL = timedelta(minutes=10)


@dataclass(frozen=True)
class NewSession:
    user: User
    token: str
    expires_at: datetime


class SessionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.sessions = UserSessionRepository(session)

    async def resolve(self, raw_token: str | None) -> User | None:
        """Return the user for a valid session token, or None."""
        if not raw_token:
            return None
        stored = await self.sessions.get_by_hash(hash_token(raw_token))
        now = utcnow()
        if stored is None or stored.revoked_at is not None or stored.expires_at <= now:
            return None
        user = stored.user
        if not user.is_active or user.deleted_at is not None:
            return None
        if now - stored.last_seen_at > _TOUCH_INTERVAL:
            stored.last_seen_at = now
            await self.session.commit()
        return user

    async def create_guest(self, *, timezone: str | None, user_agent: str | None) -> NewSession:
        user = await self.users.add(User(timezone=timezone or "UTC"))
        token = new_session_token()
        expires_at = utcnow() + timedelta(days=get_settings().session_ttl_days)
        await self.sessions.add(
            UserSession(
                user_id=user.id,
                token_hash=hash_token(token),
                expires_at=expires_at,
                user_agent=(user_agent or "")[:255] or None,
            )
        )
        await self.session.commit()
        await self.session.refresh(user)
        log.info("guest_created", user_id=str(user.id))
        return NewSession(user, token, expires_at)

    async def revoke(self, raw_token: str | None) -> None:
        if not raw_token:
            return
        stored = await self.sessions.get_by_hash(hash_token(raw_token))
        if stored is not None and stored.revoked_at is None:
            stored.revoked_at = utcnow()
            await self.session.commit()

    async def update_profile(self, user: User, data: UserUpdate) -> User:
        for field, value in data.model_dump(exclude_unset=True, exclude_none=True).items():
            setattr(user, field, value)
        await self.session.commit()
        await self.session.refresh(user)
        return user
