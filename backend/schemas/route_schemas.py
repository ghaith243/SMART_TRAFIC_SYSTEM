from datetime import datetime
from typing import Optional
from pydantic import BaseModel
from pydantic import BaseModel, ConfigDict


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

    model_config = ConfigDict(from_attributes=True)
