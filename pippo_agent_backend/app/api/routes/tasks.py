from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.database.models.models import AgentTask, TaskStep, User
from app.database.session import get_db

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("")
def list_tasks(
    db: Session = Depends(get_db),
    x_user_id: str = Header(default="demo-user", alias="X-User-ID"),
):
    user = db.query(User).filter(User.external_id == x_user_id).first()
    if not user:
        return []
    tasks = db.query(AgentTask).filter(AgentTask.user_id == user.id).order_by(AgentTask.created_at.desc()).all()
    return [
        {"id": task.id, "intent": task.intent, "status": task.status, "created_at": task.created_at}
        for task in tasks
    ]
