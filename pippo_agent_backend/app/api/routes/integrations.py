from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.database.models.models import Integration, User
from app.database.session import get_db

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("")
def list_integrations(
    db: Session = Depends(get_db),
    x_user_id: str = Header(default="demo-user", alias="X-User-ID"),
):
    user = db.query(User).filter(User.external_id == x_user_id).first()
    if not user:
        return [
            {"provider": "gmail", "connected": False},
            {"provider": "food", "connected": False, "mock": True},
            {"provider": "hotel", "connected": False, "mock": True},
        ]
    return db.query(Integration).filter(Integration.user_id == user.id).all()
