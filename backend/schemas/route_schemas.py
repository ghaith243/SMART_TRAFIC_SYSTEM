from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field

# Ids are used in URLs (/routes/{id}): a "/" would make the route impossible to edit or delete.
ID_PATTERN = r"^[\w .-]+$"


class RouteBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    length_km: Optional[float] = Field(default=None, ge=0, le=10000)
    lanes: Optional[int] = Field(default=None, ge=0, le=50)
    description: Optional[str] = Field(default=None, max_length=2000)
    priority: int = Field(default=1, ge=0, le=100)


class RouteCreate(RouteBase):
    id: str = Field(..., min_length=1, max_length=64, pattern=ID_PATTERN)


class RouteUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    length_km: Optional[float] = Field(default=None, ge=0, le=10000)
    lanes: Optional[int] = Field(default=None, ge=0, le=50)
    description: Optional[str] = Field(default=None, max_length=2000)
    priority: Optional[int] = Field(default=None, ge=0, le=100)


class RouteRead(RouteBase):
    id: str
    # Rows imported outside the API may have no created_at; listing must not fail because of it.
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
