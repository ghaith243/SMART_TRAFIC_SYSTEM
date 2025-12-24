# backend/schemas/camera_schemas.py
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class CameraBase(BaseModel):
    name: str
    route_id: str  # ID de la route associée
    source_type: str  # 'local', 'rtsp', etc.
    source_url: str  # URL de la vidéo ou chemin local
    is_active: bool
    location_lat: Optional[float] = None
    location_lon: Optional[float] = None

class CameraCreate(CameraBase):
    camera_code: str  # Code unique pour la caméra

class CameraUpdate(BaseModel):
    # Tous les champs sont optionnels (update partiel depuis l'UI)
    name: Optional[str] = None
    route_id: Optional[str] = None
    source_type: Optional[str] = None
    source_url: Optional[str] = None
    is_active: Optional[bool] = None
    location_lat: Optional[float] = None
    location_lon: Optional[float] = None

class CameraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    camera_code: str
    name: str
    route_id: str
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

    video_filename: str            # nom du fichier dans static/videos
    timestamp: datetime

    vehicle_count: int
    avg_speed_kmh: float
    congestion_level: str          # LOW / MEDIUM / HIGH

    is_online: bool = True
    fps: float = 25.0
