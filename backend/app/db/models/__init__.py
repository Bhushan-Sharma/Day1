"""Import every model here so Alembic autogenerate sees the full metadata."""

from app.db.models.action_proposal import ActionProposal
from app.db.models.conversation import Conversation, Message
from app.db.models.tool_execution import ToolExecution
from app.db.models.user import User, UserSession

__all__ = ["ActionProposal", "Conversation", "Message", "ToolExecution", "User", "UserSession"]
