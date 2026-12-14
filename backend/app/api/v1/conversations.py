import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbSession, Gateway, RedisClient
from app.orchestrator.graph import Orchestrator
from app.schemas.common import PROBLEM_RESPONSES
from app.schemas.conversation import (
    ConversationCreate,
    ConversationList,
    ConversationOut,
    ConversationUpdate,
    MessageCreate,
    MessageOut,
)
from app.services.chat_service import ChatService
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/conversations", tags=["conversations"], responses=PROBLEM_RESPONSES)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_conversation(
    user: CurrentUser, session: DbSession, body: ConversationCreate | None = None
) -> ConversationOut:
    conv = await ConversationService(session).create(user, body.title if body else None)
    return ConversationOut.model_validate(conv)


@router.get("")
async def list_conversations(
    user: CurrentUser,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    before: datetime | None = None,
) -> ConversationList:
    items, next_before = await ConversationService(session).list_page(
        user, limit=limit, before=before
    )
    return ConversationList(
        items=[ConversationOut.model_validate(c) for c in items], next_before=next_before
    )


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> ConversationOut:
    return ConversationOut.model_validate(
        await ConversationService(session).get(user, conversation_id)
    )


@router.patch("/{conversation_id}")
async def rename_conversation(
    conversation_id: uuid.UUID, body: ConversationUpdate, user: CurrentUser, session: DbSession
) -> ConversationOut:
    conv = await ConversationService(session).rename(user, conversation_id, body.title)
    return ConversationOut.model_validate(conv)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> None:
    await ConversationService(session).archive(user, conversation_id)


@router.get("/{conversation_id}/messages")
async def list_messages(
    conversation_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> list[MessageOut]:
    messages = await ConversationService(session).messages_for(user, conversation_id)
    return [MessageOut.model_validate(m) for m in messages]


@router.post(
    "/{conversation_id}/messages",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": "Server-Sent Events: user_message, status, delta, "
            "assistant_message, title, error, done.",
        },
        409: {"description": "A reply is already being generated."},
        413: {"description": "Message too long."},
        429: {"description": "Rate limited."},
        503: {"description": "No AI provider configured."},
    },
)
async def send_message(
    conversation_id: uuid.UUID,
    body: MessageCreate,
    request: Request,
    user: CurrentUser,
    session: DbSession,
    redis: RedisClient,
    gateway: Gateway,
) -> StreamingResponse:
    """Send a message and stream the agent's reply."""
    service = ChatService(session, redis, gateway)
    turn = await service.prepare(user, conversation_id, body.content)
    orchestrator: Orchestrator = request.app.state.orchestrator
    return StreamingResponse(
        service.stream(turn, orchestrator),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
