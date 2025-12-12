# check_redis.py
import json
from datetime import datetime

from backend.config.settings import REDIS_URL
from backend.schemas.camera_schemas import CameraFrame
import redis

print(">>> check_redis.py starting")
print("REDIS_URL =", REDIS_URL)

try:
    r = redis.from_url(REDIS_URL, decode_responses=True)
    print("PING ->", r.ping())
except Exception as e:
    print("❌ Erreur de connexion à Redis:", repr(e))
    raise SystemExit(1)

pattern = "camera:frame:*"
keys = r.keys(pattern)
print(f"Clés qui matchent '{pattern}':", keys)

for k in keys:
    print("\n=== Contenu brut de", k, "===")
    raw = r.get(k)
    print(raw)

    try:
        data = json.loads(raw)
        if isinstance(data.get("timestamp"), str):
            data["timestamp"] = datetime.fromisoformat(data["timestamp"])
        frame = CameraFrame(**data)
        print("→ CameraFrame parsé:", frame)
    except Exception as e:
        print("❌ Erreur en parsant CameraFrame:", repr(e))

print(">>> check_redis.py done")
