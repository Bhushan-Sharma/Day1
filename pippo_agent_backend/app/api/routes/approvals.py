from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.models.models import ApprovalRequest, User
from app.database.session import get_db

router = APIRouter(prefix="/approvals", tags=["approvals"])


class ApprovalAction(BaseModel):
    approved: bool


@router.get("")
def list_approvals(
    db: Session = Depends(get_db),
    x_user_id: str = Header(default="demo-user", alias="X-User-ID"),
):
    user = db.query(User).filter(User.external_id == x_user_id).first()
    if not user:
        return []
    return db.query(ApprovalRequest).filter(
        ApprovalRequest.user_id == user.id,
        ApprovalRequest.status == "pending",
    ).all()


@router.post("/{approval_id}")
def decide_approval(
    approval_id: str,
    action: ApprovalAction,
    db: Session = Depends(get_db),
    x_user_id: str = Header(default="demo-user", alias="X-User-ID"),
):
    user = db.query(User).filter(User.external_id == x_user_id).first()
    approval = db.query(ApprovalRequest).filter(
        ApprovalRequest.id == approval_id,
        ApprovalRequest.status == "pending",
    ).first()
    if not user or not approval or approval.user_id != user.id:
        raise HTTPException(status_code=404, detail="Approval request not found")
    approval.status = "approved" if action.approved else "rejected"
    db.commit()
    return {"id": approval.id, "status": approval.status}
