# backend/services/__init__.py
from .redis_camera_service import store_latest_frame, get_latest_frame

__all__ = ["store_latest_frame", "get_latest_frame"]
