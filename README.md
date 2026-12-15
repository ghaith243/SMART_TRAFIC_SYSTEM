# SMART TRAFFIC SYSTEM

Smart traffic platform: cameras analysed by YOLO (vehicle counting, congestion), time-series metrics in
TimescaleDB, congestion-aware A* routing, a French chatbot, an admin UI (routes, cameras, users) and a
user map. FastAPI backend, Dash frontend, Docker Compose deployment behind a Caddy reverse proxy.

## Table of contents

- [Features](#features)
- [Architecture](#architecture)
- [Project structure](#project-structure)
- [Quick start](#quick-start)
- [Authentication](#authentication)
- [Database schema](#database-schema)
- [Configuration](#configuration)
- [Development without Docker](#development-without-docker)
- [Tests](#tests)
- [Common issues](#common-issues)
- [Documentation](#documentation)
- [Author](#author)
- [License](#license)

## Features

- Real-time vehicle detection and counting on camera streams (YOLO).
- Congestion metrics stored as a TimescaleDB hypertable, with configurable retention.
- Congestion-aware A* routing on a real road graph.
- Traffic predictions computed every minute.
- French-language chatbot.
- Admin UI (routes, cameras, users) and public user map.
- JWT authentication, rate limiting and token revocation.

## Architecture

Services defined in `docker-compose.yml`:

| Service       | Role                                                   | Reachable                                    |
|---------------|--------------------------------------------------------|----------------------------------------------|
| `proxy`       | Caddy: TLS, `/` -> frontend, `/api/*` -> backend       | ports 80 and 443 (only published ports)     |
| `frontend`    | Dash UI served by gunicorn (non-root)                  | internal                                     |
| `backend`     | FastAPI REST API (non-root)                            | internal, `/api` through the proxy           |
| `worker`      | YOLO processing of every active camera (non-root)      | internal                                     |
| `predictor`   | Traffic predictions every minute + retention clean-up  | internal                                     |
| `timescaledb` | PostgreSQL + TimescaleDB (hypertable `traffic_metrics`)| internal                                     |
| `redis`       | Live camera frames, rate limiting, revoked tokens      | internal                                     |

## Project structure

```text
SMART_TRAFFIC_SYSTEM/
├── backend/            FastAPI API, YOLO worker, predictor, DB initialisation
├── frontend/           Dash UI (admin and user map)
├── proxy/              Caddy reverse proxy configuration
├── scripts/            Utility scripts (e.g. backup_db.sh)
├── tests/              Backend, frontend callback and browser (e2e) tests
├── docs/               Design guide for rebuilding the project
├── .github/workflows/  CI (GitHub Actions)
├── docker-compose.yml  Full stack deployment
├── .env.example        Configuration template
└── AUDIT_REPORT.md     Security and performance audit
```

## Quick start

1. **Configure**: `cp .env.example .env` and set at least `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`,
   `ADMIN_USERNAME` / `ADMIN_EMAIL` / `ADMIN_PASSWORD` (the admin account is created at startup; sign-up only
   creates regular users). `SITE_ADDRESS=localhost` gives a self-signed certificate; a public domain gets a
   Let's Encrypt certificate automatically.
2. **Build and start**:

   ```bash
   docker compose build && docker compose up -d
   ```

3. **Open** <https://localhost> (accept the local certificate) and log in with the admin account.
4. **Logs**: `docker compose logs -f backend worker frontend proxy`.
   **Backup**: `sh scripts/backup_db.sh`.

> First run: the worker downloads the YOLO weights (`YOLO_MODEL_PATH`, default `yolov8s.pt`; `yolov8n.pt` is
> lighter) into the `yolo_models` volume. On Apple Silicon the CPU-only PyTorch wheels are used.

## Authentication

- `POST /api/auth/login` returns a JWT (60 min by default). The web UI keeps it in an HttpOnly cookie.
- Creating, updating and deleting routes and cameras, starting/stopping cameras and listing users require an
  admin token (`Authorization: Bearer <token>`); reads and camera streams stay public.
- `POST /api/auth/logout` revokes a token.
- Failed logins are limited per account and client address; `/api/auth/*` has a per-address backstop.
- Swagger is available at `/api/docs` only when `API_DOCS_ENABLED=true`.

## Database schema

The schema is created and upgraded by `python -m backend.init_db` (also run by the backend at startup):
tables, missing indexes, the TimescaleDB hypertable, the retention policy and the bootstrap admin.

## Configuration

Environment variables (see `.env.example`):

| Variable                                              | Default                                 | Role                                                                     |
|-------------------------------------------------------|-----------------------------------------|--------------------------------------------------------------------------|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | see `.env.example`                      | Database (`DATABASE_URL` overrides them for local runs)                  |
| `REDIS_URL`                                           | `redis://localhost:6379/0`              | Live camera frames, rate limiting, revoked tokens                        |
| `JWT_SECRET_KEY`                                      | random per start                        | Signs the login tokens; set it or users are logged out at every restart  |
| `JWT_EXPIRE_MINUTES`                                  | `60`                                    | Token lifetime                                                           |
| `ADMIN_USERNAME` / `ADMIN_EMAIL` / `ADMIN_PASSWORD`   | unset                                   | Admin account created at startup if missing                              |
| `SITE_ADDRESS` / `COOKIE_SECURE`                      | `localhost` / `true`                    | Public address of the proxy; cookie flag (`false` only for plain-http development) |
| `LOGIN_MAX_FAILURES` / `LOGIN_FAILURE_WINDOW_SECONDS` | `10` / `900`                            | Login attempts per account and client address before a lock              |
| `AUTH_IP_LIMIT_PER_MINUTE`                            | `120`                                   | Backstop limit on `/auth/*` per client address                           |
| `TRUSTED_PROXIES`                                     | none                                    | Networks whose `X-Forwarded-For` is trusted (compose: the stack subnet)  |
| `CONGESTION_WINDOW_MINUTES`                           | `15`                                    | Metrics older than this are ignored for routing                          |
| `GRAPH_CACHE_TTL_SEC`                                 | `60`                                    | In-memory road graph refresh period (`0` = disabled)                     |
| `METRICS_RETENTION_DAYS`                              | `0` (`30` in `.env.example`)            | Drop metrics and detections older than N days                            |
| `MAX_REQUEST_BODY_BYTES`                              | `1048576`                               | Largest accepted request body (API and UI)                               |
| `API_DOCS_ENABLED` / `API_ROOT_PATH`                  | `false` / `""` (`/api` in compose)      | Swagger toggle; path prefix behind the proxy (passed to uvicorn)         |
| `LOG_LEVEL`                                           | `INFO`                                  | Backend and workers log level (logs never contain credentials)           |
| `BACKEND_CORS_ORIGINS`                                | none in compose                         | Only needed for browser clients on another origin                        |
| `DASH_DEBUG` / `DASH_HOST` / `DASH_PORT`              | `false` / `127.0.0.1` / `8050`          | Only for `python frontend/app.py` (dev server)                           |

> Never commit your `.env` file: it is git-ignored. Always set your own strong `POSTGRES_PASSWORD`,
> `JWT_SECRET_KEY` and `ADMIN_PASSWORD`.

## Development without Docker

Run a TimescaleDB and a Redis, export `DATABASE_URL` / `REDIS_URL`, then:

```bash
uvicorn backend.main:app --reload
```

and, in `frontend/`:

```bash
API_PUBLIC_URL=http://localhost:8000 COOKIE_SECURE=false python app.py
```

## Tests

The backend suite drops every table of the database it is pointed to, so it refuses to run without an
explicit opt-in. Use a disposable database:

```bash
docker run -d --name test-db -p 5433:5432 -e POSTGRES_PASSWORD=test -e POSTGRES_DB=traffic_test timescale/timescaledb:2.11.2-pg14
docker run -d --name test-redis -p 6380:6379 redis:7
pip install -r backend/requirements_api.txt pytest httpx
ALLOW_DESTRUCTIVE_TESTS=1 DATABASE_URL=postgresql://postgres:test@localhost:5433/traffic_test REDIS_URL=redis://localhost:6380/0 pytest
```

Frontend callback tests (`tests/frontend`) and browser tests (`tests/e2e`) run against a running stack when
`FRONTEND_URL`, `BACKEND_URL`, `ADMIN_EMAIL` and `ADMIN_PASSWORD` are set (browser tests also need
`pip install playwright && playwright install chromium`). The same suite runs in GitHub Actions.

## Common issues

- **Port 80/443 already used**: change the proxy ports in `docker-compose.yml` or stop the other service.
- **"Admin account ... match the existing non-admin account"**: `ADMIN_EMAIL`/`ADMIN_USERNAME` belong to a
  regular user; pick other values.
- **Worker build is slow**: PyTorch and Ultralytics are large downloads; this is normal on first build.
- **Existing `yolo_models` volume created by an older (root) image**:
  `docker compose down && docker volume rm <project>_yolo_models`.

## Documentation

- [docs/GUIDE_CONCEPTION.md](docs/GUIDE_CONCEPTION.md): design guide for rebuilding the project.
- [AUDIT_REPORT.md](AUDIT_REPORT.md): security and performance audit.

## Author

Ghaith ([@ghaith243](https://github.com/ghaith243))

## License

No license specified yet.
