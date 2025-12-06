# backend/services/redis_camera_service.py
import json
from typing import Optional
from datetime import datetime

import redis

from ..config.settings import REDIS_URL
from ..schemas.camera_schemas import CameraFrame

redis_client = redis.from_url(REDIS_URL, decode_responses=True)


def _key_for_camera(camera_code: str) -> str:
    return f"camera:frame:{camera_code}"


def store_latest_frame(frame: CameraFrame) -> None:
    data = frame.dict()
    if isinstance(data["timestamp"], datetime):
        data["timestamp"] = data["timestamp"].isoformat()

    key = _key_for_camera(frame.camera_code)
    redis_client.set(key, json.dumps(data))
    redis_client.expire(key, 60)  # TTL 60s


def get_latest_frame(camera_code: str) -> Optional[CameraFrame]:
    raw = redis_client.get(_key_for_camera(camera_code))
    if not raw:
        return None

    data = json.loads(raw)
    if isinstance(data.get("timestamp"), str):
        data["timestamp"] = datetime.fromisoformat(data["timestamp"])

    return CameraFrame(**data)
