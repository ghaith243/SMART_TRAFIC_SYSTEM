from typing import List, Optional

from pydantic import BaseModel, Field

from .map_schema import PathPoint


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=500)
    user_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    user_lon: Optional[float] = Field(default=None, ge=-180, le=180)


class ChatResponse(BaseModel):
    reply: str
    intent: str
    origin: Optional[str] = None
    destination: Optional[str] = None
    horizon_minutes: Optional[int] = None
    is_congested: Optional[bool] = None
    congestion_level: Optional[str] = None
    route_ids: List[str] = Field(default_factory=list)
    camera_code: Optional[str] = None
    camera_name: Optional[str] = None
    camera_route_id: Optional[str] = None
    camera_is_active: Optional[bool] = None
    camera_congestion_level: Optional[str] = None
    camera_vehicle_count: Optional[int] = None
    camera_lat: Optional[float] = None
    camera_lon: Optional[float] = None
    path: List[PathPoint] = Field(default_factory=list)
    total_length_m: float = 0.0
    total_cost: float = 0.0
    suggestions: List[str] = Field(default_factory=list)
