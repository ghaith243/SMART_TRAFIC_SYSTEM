# backend/schemas/camera_schemas.py
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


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
