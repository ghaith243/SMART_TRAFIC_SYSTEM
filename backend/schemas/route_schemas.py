from datetime import datetime
from typing import Optional
from pydantic import BaseModel


# -------------------------
# ROUTES
# -------------------------

class RouteBase(BaseModel):
    name: str
    length_km: Optional[float] = None
    lanes: Optional[int] = None
    description: Optional[str] = None
    priority: int = 1


class RouteCreate(RouteBase):
    id: str  # ex: "R1", "R2", ...


class RouteUpdate(BaseModel):
    name: Optional[str] = None
    length_km: Optional[float] = None
    lanes: Optional[int] = None
    description: Optional[str] = None
    priority: Optional[int] = None


class RouteRead(RouteBase):
    id: str
    created_at: datetime

    class Config:
        orm_mode = True  # permet de retourner des objets SQLAlchemy directement
