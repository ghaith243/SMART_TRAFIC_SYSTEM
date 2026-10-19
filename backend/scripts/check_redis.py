import json
import re
from datetime import datetime, timezone

import redis
from backend.config.settings import REDIS_URL
from backend.schemas.camera_schemas import CameraFrame

print("check_redis.py starting")
print("REDIS_URL =", re.sub(r"://([^:@/]+):[^@]*@", r"://\1:***@", REDIS_URL))

try:
    r = redis.from_url(REDIS_URL, decode_responses=True)
    print("PING ->", r.ping())
except Exception as e:
    print("Redis connection error:", repr(e))
    raise SystemExit(1)

pattern = "camera:frame:*"
keys = list(r.scan_iter(match=pattern, count=100))
print(f"Matching keys '{pattern}':", keys)

for k in keys:
    print("\n=== Raw content of", k, "===")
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
        print("Parsed CameraFrame:", frame)
    except Exception as e:
        print("Parsed CameraFrame:", repr(e))

print("check_redis.py done")
