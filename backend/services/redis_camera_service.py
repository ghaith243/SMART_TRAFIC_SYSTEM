import json
import logging
import math
from datetime import datetime, timezone
from typing import Optional, Any, Dict

import redis

from ..config.settings import REDIS_URL
from ..schemas.camera_schemas import CameraFrame

logger = logging.getLogger(__name__)

TTL_SECONDS = 120


redis_client = redis.from_url(REDIS_URL, decode_responses=True)


redis_bin_client = redis.from_url(REDIS_URL, decode_responses=False)


def _frame_key(camera_code: str) -> str:
    return f"camera:frame:{camera_code}"


def _jpeg_key(camera_code: str) -> str:
    return f"camera:jpeg:{camera_code}"


def _raw_jpeg_key(camera_code: str) -> str:
    return f"camera:raw_jpeg:{camera_code}"


def _model_to_dict(model: Any) -> Dict[str, Any]:
    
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

        return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)

    if not ts:
        return datetime.now(timezone.utc)

    if isinstance(ts, str):
        s = ts.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            return datetime.now(timezone.utc)

    return datetime.now(timezone.utc)


def _coerce_float(value: Any, default: float) -> float:
    try:
        fval = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(fval):
        return default
    return fval


def _build_camera_frame(data: Dict[str, Any]) -> Optional[CameraFrame]:

    data["timestamp"] = _parse_iso_datetime(data.get("timestamp"))
    data["vehicle_count"] = int(data.get("vehicle_count") or 0)
    data["avg_speed_kmh"] = _coerce_float(data.get("avg_speed_kmh"), 0.0)
    data["fps"] = _coerce_float(data.get("fps"), 25.0)
    if not data.get("congestion_level"):
        data["congestion_level"] = "N/A"

    try:

        if hasattr(CameraFrame, "model_validate"):
            return CameraFrame.model_validate(data)

        return CameraFrame(**data)
    except Exception as e:
        logger.warning(f"Error building CameraFrame: {e} | data={data}")
        return None


def store_latest_annotated_jpeg(camera_code: str, jpeg_bytes: bytes, ttl_seconds: int = TTL_SECONDS) -> None:
    if not camera_code or not jpeg_bytes:
        return
    key = _jpeg_key(camera_code)
    try:
        redis_bin_client.setex(key, ttl_seconds, jpeg_bytes)
    except Exception as e:
        logger.warning(f"Error storing annotated jpeg for {camera_code}: {e}")


def get_latest_annotated_jpeg(camera_code: str) -> Optional[bytes]:
    if not camera_code:
        return None
    key = _jpeg_key(camera_code)
    try:
        return redis_bin_client.get(key)
    except Exception as e:
        logger.warning(f"Error reading annotated jpeg for {camera_code}: {e}")
        return None


def store_latest_raw_jpeg(camera_code: str, jpeg_bytes: bytes, ttl_seconds: int = TTL_SECONDS) -> None:
    if not camera_code or not jpeg_bytes:
        return
    key = _raw_jpeg_key(camera_code)
    try:
        redis_bin_client.setex(key, ttl_seconds, jpeg_bytes)
    except Exception as e:
        logger.warning(f"Error storing raw jpeg for {camera_code}: {e}")


def get_latest_raw_jpeg(camera_code: str) -> Optional[bytes]:
    if not camera_code:
        return None
    key = _raw_jpeg_key(camera_code)
    try:
        return redis_bin_client.get(key)
    except Exception as e:
        logger.warning(f"Error reading raw jpeg for {camera_code}: {e}")
        return None


def store_latest_frame(frame: CameraFrame, ttl_seconds: int = TTL_SECONDS) -> None:
    if not frame or not getattr(frame, "camera_code", None):
        return

    key = _frame_key(frame.camera_code)
    data = _model_to_dict(frame)

    try:
        payload = json.dumps(data)
        redis_client.setex(key, ttl_seconds, payload)
    except Exception as e:
        logger.warning(f"Error storing latest frame for {frame.camera_code}: {e}")


def get_latest_frame(camera_code: str) -> Optional[CameraFrame]:
    if not camera_code:
        return None

    key = _frame_key(camera_code)

    try:
        raw = redis_client.get(key)
    except Exception as e:
        logger.warning(f"Error reading latest frame for {camera_code}: {e}")
        return None

    if not raw:
        return None

    try:
        data = json.loads(raw)
    except Exception as e:
        logger.warning(f"Error decoding JSON for {camera_code}: {e} | raw={raw}")
        return None

    return _build_camera_frame(data)

def get_latest_frames_bulk(camera_codes: list[str]) -> dict[str, CameraFrame]:
   
    if not camera_codes:
        return {}

    keys = [_frame_key(code) for code in camera_codes]

    try:
        raws = redis_client.mget(keys)
    except Exception as e:
        logger.warning(f"Error bulk reading frames: {e}")
        return {}

    out: dict[str, CameraFrame] = {}
    for code, raw in zip(camera_codes, raws):
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue

        frame = _build_camera_frame(data)
        if frame:
            out[code] = frame

    return out
