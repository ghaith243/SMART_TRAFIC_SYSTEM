# check_redis.py
import json
from datetime import datetime, timezone

import redis
from backend.config.settings import REDIS_URL
from backend.schemas.camera_schemas import CameraFrame

print(">>> check_redis.py starting")
print("REDIS_URL =", REDIS_URL)

try:
    r = redis.from_url(REDIS_URL, decode_responses=True)
    print("PING ->", r.ping())
except Exception as e:
    print("❌ Erreur de connexion à Redis:", repr(e))
    raise SystemExit(1)

pattern = "camera:frame:*"
keys = list(r.scan_iter(match=pattern, count=100))
print(f"Clés qui matchent '{pattern}':", keys)

for k in keys:
    print("\n=== Contenu brut de", k, "===")
    raw = r.get(k)
    print(raw)

    try:
        data = json.loads(raw)
        ts = data.get("timestamp")
        if isinstance(ts, str):
            ts = ts.replace("Z", "+00:00")
            dt = datetime.fromisoformat(ts)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            data["timestamp"] = dt

        frame = CameraFrame(**data)
        print("→ CameraFrame parsé:", frame)
    except Exception as e:
        print("❌ Erreur en parsant CameraFrame:", repr(e))

print(">>> check_redis.py done")
