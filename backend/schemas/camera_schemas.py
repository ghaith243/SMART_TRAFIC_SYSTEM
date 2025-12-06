# backend/schemas/camera_schemas.py
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class CameraBase(BaseModel):
    name: str
    route_id: str  # ID de la route associée
    source_type: str  # 'local', 'rtsp', etc.
    source_url: str  # URL de la vidéo ou chemin local
    is_active: bool

class CameraCreate(CameraBase):
    camera_code: str  # Code unique pour la caméra

class CameraUpdate(BaseModel):
    name: Optional[str]
    route_id: Optional[str]
    source_type: Optional[str]
    source_url: Optional[str]
    is_active: Optional[bool]

class CameraResponse(CameraBase):
    id: int

    class Config:
        orm_mode = True  # Permet de convertir un objet SQLAlchemy en Pydantic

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
