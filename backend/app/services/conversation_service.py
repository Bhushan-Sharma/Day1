import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.models import Conversation, Message, User
from app.db.repositories.conversations import ConversationRepository, MessageRepository


class ConversationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.conversations = ConversationRepository(session)
        self.messages = MessageRepository(session)

    async def get(self, user: User, conversation_id: uuid.UUID) -> Conversation:
        conversation = await self.conversations.get_for_user(conversation_id, user.id)
        if conversation is None:
            # Same response for "missing" and "someone else's" so IDs cannot be probed.
            raise NotFoundError("Conversation not found.")
        return conversation

    async def create(self, user: User, title: str | None) -> Conversation:
        conversation = await self.conversations.add(
            Conversation(user_id=user.id, title=title or None)
        )
        await self.session.commit()
        await self.session.refresh(conversation)
        return conversation

    async def list_page(
        self, user: User, *, limit: int, before: datetime | None
    ) -> tuple[list[Conversation], datetime | None]:
        items = await self.conversations.list_for_user(user.id, limit=limit + 1, before=before)
        has_more = len(items) > limit
        items = items[:limit]
        return items, (items[-1].last_message_at if has_more and items else None)

    async def rename(self, user: User, conversation_id: uuid.UUID, title: str) -> Conversation:
        conversation = await self.get(user, conversation_id)
        conversation.title = title
        await self.session.commit()
        await self.session.refresh(conversation)
        return conversation

    async def archive(self, user: User, conversation_id: uuid.UUID) -> None:
        conversation = await self.get(user, conversation_id)
        conversation.status = "archived"
        await self.session.commit()

    async def messages_for(self, user: User, conversation_id: uuid.UUID) -> list[Message]:
        await self.get(user, conversation_id)
        return await self.messages.for_conversation(conversation_id)
