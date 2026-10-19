from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field

from .route_schemas import ID_PATTERN

SOURCE_TYPE_PATTERN = r"^(local|rtsp|http|https)$"


class CameraBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    route_id: Optional[str] = Field(default=None, max_length=64)
    source_type: str = Field(..., pattern=SOURCE_TYPE_PATTERN)
    source_url: str = Field(..., min_length=1, max_length=2048)
    is_active: bool
    location_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    location_lon: Optional[float] = Field(default=None, ge=-180, le=180)


class CameraCreate(CameraBase):
    camera_code: str = Field(..., min_length=1, max_length=64, pattern=ID_PATTERN)


class CameraUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    route_id: Optional[str] = Field(default=None, max_length=64)
    source_type: Optional[str] = Field(default=None, pattern=SOURCE_TYPE_PATTERN)
    source_url: Optional[str] = Field(default=None, min_length=1, max_length=2048)
    is_active: Optional[bool] = None
    location_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    location_lon: Optional[float] = Field(default=None, ge=-180, le=180)


class CameraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    camera_code: str
    name: str
    route_id: Optional[str] = None
    source_type: str
    source_url: str
    is_active: bool

    location_lat: Optional[float] = None
    location_lon: Optional[float] = None

    congestion_level: str = "N/A"
    vehicle_count: int = 0
    avg_speed_kmh: float = 0.0


class CameraFrame(BaseModel):
    camera_code: str
    route_id: Optional[str] = None

    video_filename: str
    timestamp: datetime

    vehicle_count: int
    avg_speed_kmh: float
    congestion_level: str

    is_online: bool = True
    fps: float = 25.0
