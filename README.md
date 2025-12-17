# SMART_TRAFFIC_SYSTEM

A containerized smart traffic platform combining a FastAPI backend, a computer-vision worker (YOLO/Ultralytics), and a time-series database stack (TimescaleDB + PostgreSQL). The system uses RabbitMQ for asynchronous processing and Redis for caching/state.

Tech Stack

Backend API: FastAPI (Uvicorn)

Worker: Python worker for camera/video processing (Ultralytics YOLO)

Database: TimescaleDB (PostgreSQL + time-series)

Messaging: RabbitMQ

Cache: Redis

Containerization: Docker + Docker Compose

Services
Service	Description	Default Ports
backend	FastAPI REST API	8000
worker	YOLO processing worker (consumes queues)	—
timescaledb	PostgreSQL + Timescale extension	5432
rabbitmq	Message broker	5672
rabbitmq UI	Management console	15672
redis	Cache / fast state	6379

RabbitMQ UI: http://localhost:15672 (default: guest/guest unless changed)

Project Structure (typical)
smart_traffic_system/
├─ docker-compose.yml
├─ backend/
│  ├─ Dockerfile
│  ├─ Dockerfile.worker
│  ├─ requirements_api.txt
│  ├─ requirements_worker.txt
│  ├─ alembic/
│  └─ backend/
│     ├─ main.py
│     ├─ workers/
│     ├─ schemas/
│     └─ ...
└─ README.md

Prerequisites

Docker Desktop (Windows/macOS/Linux)

Docker Compose v2+

Git

Quick Start (Docker)

From the project root (where docker-compose.yml is located):

1) Build images
docker compose build backend worker

2) Start the stack
docker compose up -d

3) Verify status
docker compose ps

4) View logs
docker compose logs -f backend
docker compose logs -f worker


Expected backend log:

Uvicorn running on http://0.0.0.0:8000

Worker note:

On first run, Ultralytics may download the YOLO weights (e.g., yolov8n.pt). This is expected.

Database Migrations (Alembic)

Once containers are up, apply migrations from inside the backend container:

docker compose exec backend alembic upgrade head

Timescale hypertable

If you use Timescale hypertables, ensure the migration:

Creates the extension

Converts traffic_metrics into a hypertable after the table is created

Example snippet (inside an Alembic migration upgrade()):

op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb;")
op.execute("""
    SELECT create_hypertable(
        'traffic_metrics',
        'timestamp',
        if_not_exists => TRUE
    );
""")

Common Issues & Fixes
OpenCV error: ImportError: libGL.so.1

This occurs when using GUI-linked OpenCV wheels inside minimal containers.

Recommended fix (worker):
Use opencv-python-headless in:

backend/requirements_worker.txt

Then rebuild and recreate the worker:

docker compose build --no-cache worker
docker compose up -d --force-recreate worker

Ultralytics warning: YOLO_CONFIG_DIR is not writable

Example:

using '/tmp/Ultralytics'

This is not blocking. You can ignore it unless you need persistent YOLO settings.

Worker build is slow

Large dependencies (Torch/Ultralytics) can download hundreds of MB. This is normal on first build.

Useful Commands

Recreate only one service:

docker compose up -d --force-recreate worker


Run a quick Python check inside the worker image:

docker compose run --rm --entrypoint python worker -c "import pydantic; print('pydantic OK', pydantic.__version__)"


Open a shell:

docker compose exec backend bash
docker compose exec worker bash


Stop everything:

docker compose down

Git Notes (Windows line endings + venv)

If you see warnings like LF will be replaced by CRLF, it’s normal on Windows.

Do not commit virtual environments (.venv/). Ensure you have a .gitignore including:

.venv/
__pycache__/
*.pyc
.env
.DS_Store

License

Specify your license here (e.g., MIT) or remove this section.
