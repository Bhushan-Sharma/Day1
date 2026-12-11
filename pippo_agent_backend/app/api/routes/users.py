from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.models.models import User, UserPreference
from app.database.session import get_db

router = APIRouter(prefix="/users", tags=["users"])


class Preferences(BaseModel):
    preferences: dict[str, object]


@router.get("/preferences")
def get_preferences(
    db: Session = Depends(get_db),
    x_user_id: str = Header(default="demo-user", alias="X-User-ID"),
):
    user = db.query(User).filter(User.external_id == x_user_id).first()
    if not user:
        return {"preferences": {}}
    rows = db.query(UserPreference).filter(UserPreference.user_id == user.id).all()
    return {"preferences": {row.key: row.value for row in rows}}


@router.put("/preferences")
def set_preferences(
    payload: Preferences,
    db: Session = Depends(get_db),
    x_user_id: str = Header(default="demo-user", alias="X-User-ID"),
):
    user = db.query(User).filter(User.external_id == x_user_id).first()
    if not user:
        user = User(external_id=x_user_id)
        db.add(user)
        db.flush()
    for key, value in payload.preferences.items():
        row = db.query(UserPreference).filter(
            UserPreference.user_id == user.id,
            UserPreference.key == key,
        ).first()
        if row:
            row.value = {"value": value}
        else:
            db.add(UserPreference(user_id=user.id, key=key, value={"value": value}))
    db.commit()
    return payload
