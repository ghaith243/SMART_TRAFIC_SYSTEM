from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from .deps import require_admin

router = APIRouter(
    prefix="/users",
    tags=["users"],
)


@router.get("/", response_model=list[schemas.UserRead])
def list_users(include_admin: bool = False, db: Session = Depends(get_db), _admin=Depends(require_admin)):
    query = db.query(models.User)
    if not include_admin:
        query = query.filter(models.User.role != "admin")
    return query.order_by(models.User.created_at.desc()).all()
