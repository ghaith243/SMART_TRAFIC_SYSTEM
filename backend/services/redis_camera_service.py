# backend/services/redis_camera_service.py

import json
from typing import Optional
from datetime import datetime

import redis

from ..config.settings import REDIS_URL
from ..schemas.camera_schemas import CameraFrame


# Connexion Redis (unifiée pour API + worker)
redis_client = redis.from_url(REDIS_URL, decode_responses=True)


def _key_for_camera(camera_code: str) -> str:
    """
    Clé unique pour stocker le dernier frame d'une caméra.
    Exemple: camera:frame:cam1
    """
    return f"camera:frame:{camera_code}"


def store_latest_frame(frame: CameraFrame) -> None:
    """
    Stocke le dernier frame d'une caméra dans Redis (JSON sérialisé).
    Écrase toujours l'ancien frame.
    """
    data = frame.model_dump()
    # sérialisation du datetime en ISO
    if isinstance(data.get("timestamp"), datetime):
        data["timestamp"] = data["timestamp"].isoformat()

    key = _key_for_camera(frame.camera_code)
    payload = json.dumps(data)

    redis_client.set(key, payload)
    # TTL 60s pour éviter que la donnée reste éternellement
    redis_client.expire(key, 60)


def get_latest_frame(camera_code: str) -> Optional[CameraFrame]:
    """
    Récupère le dernier frame d'une caméra.
    Retourne None s'il n'y a rien en Redis.
    """
    key = _key_for_camera(camera_code)
    raw = redis_client.get(key)
    if not raw:
        return None

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"[REDIS] Error decoding JSON for {camera_code}: {e}")
        return None

    ts = data.get("timestamp")
    if isinstance(ts, str):
        try:
            data["timestamp"] = datetime.fromisoformat(ts)
        except ValueError:
            print(f"[REDIS] Invalid timestamp for {camera_code}: {ts}")
            data["timestamp"] = datetime.utcnow()

    try:
        return CameraFrame(**data)
    except Exception as e:
        print(f"[REDIS] Error building CameraFrame for {camera_code}: {e}")
        return None
