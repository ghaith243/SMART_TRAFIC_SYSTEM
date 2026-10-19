import ipaddress
import os
import secrets
import warnings
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

ENV_PATH = BASE_DIR.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


def _csv_env(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default).strip()
    if not raw:
        return []
    return [x.strip() for x in raw.split(",") if x.strip()]


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# ---------- DATABASE ----------
def normalize_database_url(url: str) -> str:
    # SQLAlchemy >= 2.1 maps "postgresql://" to psycopg 3; this project ships psycopg2.
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


def _database_url() -> str:
    explicit = os.getenv("DATABASE_URL", "").strip()
    if explicit:
        return normalize_database_url(explicit)
    # Built from parts so that passwords with special characters do not need URL-encoding.
    user = quote_plus(os.getenv("POSTGRES_USER", "postgres"))
    password = quote_plus(os.getenv("POSTGRES_PASSWORD", "haya"))
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    name = os.getenv("POSTGRES_DB", "traffic_db")
    return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{name}"


DATABASE_URL = _database_url()

# ---------- API ----------
# (The "/api" prefix behind the reverse proxy is given to uvicorn with --root-path, see the Dockerfile.)
# Swagger/ReDoc are off unless explicitly enabled.
API_DOCS_ENABLED = _bool_env("API_DOCS_ENABLED", False)
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"

# ---------- CORS ----------
CORS_ORIGINS = _csv_env(
    "BACKEND_CORS_ORIGINS",
    "http://127.0.0.1:8050,http://localhost:8050",
)

# Proxies whose X-Forwarded-For header is trusted (comma-separated IPs or CIDR networks).
# Requests coming from any other address use the TCP peer address.
TRUSTED_PROXIES = []
for _raw in _csv_env("TRUSTED_PROXIES"):
    try:
        TRUSTED_PROXIES.append(ipaddress.ip_network(_raw, strict=False))
    except ValueError:
        warnings.warn(f"Ignoring invalid TRUSTED_PROXIES entry: {_raw!r}", stacklevel=1)

# ---------- AUTH ----------
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "").strip()
if not JWT_SECRET_KEY:
    # Random per-process secret: tokens are invalidated on restart. Set JWT_SECRET_KEY to persist them.
    JWT_SECRET_KEY = secrets.token_urlsafe(48)
    warnings.warn("JWT_SECRET_KEY is not set; using a random secret for this process.", stacklevel=1)
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

# Login throttling: attempts per (account, client IP) inside a window; a successful login resets it.
LOGIN_MAX_FAILURES = int(os.getenv("LOGIN_MAX_FAILURES", "10"))
LOGIN_FAILURE_WINDOW_SECONDS = int(os.getenv("LOGIN_FAILURE_WINDOW_SECONDS", "900"))
# Backstop per client IP on /auth/* (the real client IP is taken from trusted proxies, see TRUSTED_PROXIES).
AUTH_IP_LIMIT_PER_MINUTE = int(os.getenv("AUTH_IP_LIMIT_PER_MINUTE", "120"))

# ---------- BOOTSTRAP ADMIN (optional) ----------
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "").strip()
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

# ---------- DATA RETENTION ----------
METRICS_RETENTION_DAYS = int(os.getenv("METRICS_RETENTION_DAYS", "0"))

# ---------- REDIS ----------
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# ---------- STATIC & VIDEOS ----------
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

VIDEO_BASE_PATH = Path(os.getenv("VIDEO_BASE_PATH", str(STATIC_DIR / "videos")))
VIDEO_BASE_PATH.mkdir(parents=True, exist_ok=True)
