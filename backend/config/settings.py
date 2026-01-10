# backend/config/settings.py
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # dossier backend/

ENV_PATH = BASE_DIR.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

def _csv_env(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default).strip()
    if not raw:
        return []
    return [x.strip() for x in raw.split(",") if x.strip()]

# ---------- DATABASE ----------
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:haya@localhost:5432/traffic_db",
)

# ---------- CORS ----------
# Priorité à l'env, fallback sur localhost
CORS_ORIGINS = _csv_env(
    "BACKEND_CORS_ORIGINS",
    "http://127.0.0.1:8050,http://localhost:8050",
)

# ---------- AUTH ----------
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-me-in-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

# ---------- RABBITMQ ----------
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD", "guest")

CAMERA_EXCHANGE = os.getenv("CAMERA_EXCHANGE", "traffic.camera")
CAMERA_COMMAND_QUEUE = os.getenv("CAMERA_COMMAND_QUEUE", "traffic.camera.commands")
CAMERA_ROUTING_KEY_PREFIX = os.getenv("CAMERA_ROUTING_KEY_PREFIX", "traffic.camera.command.")

# ---------- REDIS ----------
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# ---------- STATIC & VIDEOS ----------
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

# si VIDEO_BASE_PATH env est défini => on l'utilise, sinon default
VIDEO_BASE_PATH = Path(os.getenv("VIDEO_BASE_PATH", str(STATIC_DIR / "videos")))
VIDEO_BASE_PATH.mkdir(parents=True, exist_ok=True)
