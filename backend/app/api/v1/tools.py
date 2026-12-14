from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.schemas.common import PROBLEM_RESPONSES
from app.schemas.tool import ToolOut
from app.tools.catalog import get_tool_registry

router = APIRouter(tags=["tools"], responses=PROBLEM_RESPONSES)


@router.get("/tools")
async def list_tools(_: CurrentUser) -> list[ToolOut]:
    """Tools the agent can use right now. Never includes credentials or configuration."""
    return [
        ToolOut(
            name=t.name,
            description=t.description,
            domain=t.domain,
            side_effect=t.side_effect.value,
            source=t.source,
            is_mock=t.is_mock,
            input_schema=t.input_model.model_json_schema(),
        )
        for t in get_tool_registry().all()
    ]
