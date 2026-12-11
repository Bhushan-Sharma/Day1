from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.router import orchestrator
from app.database.models.models import AgentTask, Conversation, Message, ToolExecution, User
from app.database.session import get_db

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    task_id: str
    intent: str
    tool: str | None
    tool_output: dict | None = None
    response: str


@router.post("", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    x_user_id: str = Header(default="demo-user", alias="X-User-ID"),
):
    user = db.query(User).filter(User.external_id == x_user_id).first()
    if not user:
        user = User(external_id=x_user_id)
        db.add(user)
        db.flush()

    conversation = None
    if payload.conversation_id:
        conversation = db.query(Conversation).filter(
            Conversation.id == payload.conversation_id,
            Conversation.user_id == user.id,
        ).first()
    if not conversation:
        conversation = Conversation(user_id=user.id)
        db.add(conversation)
        db.flush()

    db.add(Message(conversation_id=conversation.id, role="user", content=payload.message))
    result = orchestrator.run(payload.message)
    task = AgentTask(
        user_id=user.id,
        conversation_id=conversation.id,
        status="completed",
        intent=result["intent"],
    )
    db.add(task)
    db.flush()
    if result["tool"]:
        db.add(ToolExecution(
            task_id=task.id,
            tool_name=result["tool"],
            input={},
            output=result["tool_output"] or {},
        ))
    db.add(Message(conversation_id=conversation.id, role="assistant", content=result["response"]))
    db.commit()
    return ChatResponse(conversation_id=conversation.id, task_id=task.id, **result)
