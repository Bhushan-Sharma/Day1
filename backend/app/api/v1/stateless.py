from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.api.deps import Gateway, RedisClient, client_ip
from app.orchestrator.graph import Orchestrator
from app.schemas.common import PROBLEM_RESPONSES
from app.schemas.stateless import StatelessChatRequest
from app.services.stateless_chat import StatelessChatService

router = APIRouter(prefix="/chat", tags=["chat"], responses=PROBLEM_RESPONSES)


@router.post(
    "/stateless",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stateless_chat(
    body: StatelessChatRequest, request: Request, redis: RedisClient, gateway: Gateway
) -> StreamingResponse:
    """Reply to a conversation the browser keeps. Needs no database and no session;
    nothing is stored. Same event stream as conversation messages, without
    `user_message` and `title`; read-only tools only."""
    service = StatelessChatService(redis, gateway)
    ctx = await service.prepare(body, client_ip(request))
    orchestrator: Orchestrator = request.app.state.stateless_orchestrator
    return StreamingResponse(
        service.stream(ctx, orchestrator),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
