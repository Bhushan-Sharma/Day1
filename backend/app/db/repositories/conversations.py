import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Conversation, Message


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_for_user(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> Conversation | None:
        result = await self.session.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
                Conversation.status == "active",
            )
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self, user_id: uuid.UUID, *, limit: int, before: datetime | None
    ) -> list[Conversation]:
        stmt = select(Conversation).where(
            Conversation.user_id == user_id, Conversation.status == "active"
        )
        if before is not None:
            stmt = stmt.where(Conversation.last_message_at < before)
        stmt = stmt.order_by(Conversation.last_message_at.desc()).limit(limit)
        return list((await self.session.execute(stmt)).scalars())

    async def add(self, conversation: Conversation) -> Conversation:
        self.session.add(conversation)
        await self.session.flush()
        return conversation


class MessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def for_conversation(
        self, conversation_id: uuid.UUID, *, limit: int | None = None
    ) -> list[Message]:
        """Messages oldest-first. With `limit`, returns the most recent `limit` messages."""
        stmt = select(Message).where(Message.conversation_id == conversation_id)
        if limit is None:
            return list((await self.session.execute(stmt.order_by(Message.created_at))).scalars())
        recent = list(
            (
                await self.session.execute(stmt.order_by(Message.created_at.desc()).limit(limit))
            ).scalars()
        )
        return recent[::-1]

    async def add(self, message: Message) -> Message:
        self.session.add(message)
        await self.session.flush()
        return message
