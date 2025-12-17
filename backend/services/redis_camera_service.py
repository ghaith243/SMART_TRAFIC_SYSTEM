# backend/services/redis_camera_service.py

import json
from datetime import datetime
from typing import Optional, Any, Dict

import redis

from ..config.settings import REDIS_URL
from ..schemas.camera_schemas import CameraFrame

TTL_SECONDS = 60

# Client JSON (strings)
redis_client = redis.from_url(REDIS_URL, decode_responses=True)

# Client BINARY (bytes) pour JPEG
redis_bin_client = redis.from_url(REDIS_URL, decode_responses=False)


def _frame_key(camera_code: str) -> str:
    return f"camera:frame:{camera_code}"


def _jpeg_key(camera_code: str) -> str:
    return f"camera:jpeg:{camera_code}"


def _model_to_dict(model: Any) -> Dict[str, Any]:
    """
    Pydantic v2 -> model_dump(mode="json") (datetime -> str ISO)
    Pydantic v1 -> dict() (datetime reste datetime => on convertit)
    """
    if hasattr(model, "model_dump"):
        data = model.model_dump(mode="json")
    else:
        data = model.dict()

    ts = data.get("timestamp")
    if isinstance(ts, datetime):
        data["timestamp"] = ts.isoformat()

    return data


def _parse_iso_datetime(ts: Any) -> datetime:
    if isinstance(ts, datetime):
        return ts
    if not ts:
        return datetime.utcnow()

    if isinstance(ts, str):
        # support "Z"
        s = ts.replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(s)
        except Exception:
            return datetime.utcnow()

    return datetime.utcnow()


def _build_camera_frame(data: Dict[str, Any]) -> Optional[CameraFrame]:
    # normalise timestamp
    data["timestamp"] = _parse_iso_datetime(data.get("timestamp"))

    try:
        # Pydantic v2
        if hasattr(CameraFrame, "model_validate"):
            return CameraFrame.model_validate(data)
        # Pydantic v1
        return CameraFrame(**data)
    except Exception as e:
        print(f"[REDIS] Error building CameraFrame: {e} | data={data}")
        return None


# =========================
# JPEG (annotated) storage
# =========================
def store_latest_annotated_jpeg(camera_code: str, jpeg_bytes: bytes, ttl_seconds: int = TTL_SECONDS) -> None:
    if not camera_code or not jpeg_bytes:
        return
    key = _jpeg_key(camera_code)
    try:
        # set + TTL en 1 commande
        redis_bin_client.setex(key, ttl_seconds, jpeg_bytes)
    except Exception as e:
        print(f"[REDIS] Error storing annotated jpeg for {camera_code}: {e}")


def get_latest_annotated_jpeg(camera_code: str) -> Optional[bytes]:
    if not camera_code:
        return None
    key = _jpeg_key(camera_code)
    try:
        return redis_bin_client.get(key)
    except Exception as e:
        print(f"[REDIS] Error reading annotated jpeg for {camera_code}: {e}")
        return None


# =========================
# Latest frame JSON storage
# =========================
def store_latest_frame(frame: CameraFrame, ttl_seconds: int = TTL_SECONDS) -> None:
    if not frame or not getattr(frame, "camera_code", None):
        return

    key = _frame_key(frame.camera_code)
    data = _model_to_dict(frame)

    try:
        payload = json.dumps(data)
        redis_client.setex(key, ttl_seconds, payload)
    except Exception as e:
        print(f"[REDIS] Error storing latest frame for {frame.camera_code}: {e}")


def get_latest_frame(camera_code: str) -> Optional[CameraFrame]:
    if not camera_code:
        return None

    key = _frame_key(camera_code)

    try:
        raw = redis_client.get(key)
    except Exception as e:
        print(f"[REDIS] Error reading latest frame for {camera_code}: {e}")
        return None

    if not raw:
        return None

    try:
        data = json.loads(raw)
    except Exception as e:
        print(f"[REDIS] Error decoding JSON for {camera_code}: {e} | raw={raw}")
        return None

    return _build_camera_frame(data)
