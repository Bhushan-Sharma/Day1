import uuid

from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DbSession, RedisClient
from app.schemas.action import ActionConfirm, ActionOut
from app.schemas.common import PROBLEM_RESPONSES
from app.services.action_service import ActionService

router = APIRouter(prefix="/actions", tags=["actions"], responses=PROBLEM_RESPONSES)


def _service(request: Request, session: DbSession, redis: RedisClient) -> ActionService:
    return ActionService(session, redis, request.app.state.orchestrator.executor)


@router.get("/{action_id}")
async def get_action(
    action_id: uuid.UUID,
    user: CurrentUser,
    request: Request,
    session: DbSession,
    redis: RedisClient,
) -> ActionOut:
    return ActionOut.model_validate(await _service(request, session, redis).get(user, action_id))


@router.post("/{action_id}/confirm")
async def confirm_action(
    action_id: uuid.UUID,
    body: ActionConfirm,
    user: CurrentUser,
    request: Request,
    session: DbSession,
    redis: RedisClient,
) -> ActionOut:
    """Run a proposed action with its stored details. Only the user can call this."""
    p = await _service(request, session, redis).confirm(
        user, action_id, confirmed_hash=body.args_hash, confirm_total=body.confirm_total
    )
    return ActionOut.model_validate(p)


@router.post("/{action_id}/cancel")
async def cancel_action(
    action_id: uuid.UUID,
    user: CurrentUser,
    request: Request,
    session: DbSession,
    redis: RedisClient,
) -> ActionOut:
    return ActionOut.model_validate(await _service(request, session, redis).cancel(user, action_id))
