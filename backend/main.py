from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import DataError

from .init_db import main as initialize_database
from .logging_config import configure_logging
from .middleware import BodySizeLimitMiddleware, RequestSanityMiddleware, SecurityHeadersMiddleware
from .config.settings import API_DOCS_ENABLED, STATIC_DIR, CORS_ORIGINS

from .api import routes as routes_router
from .api import cameras as cameras_router
from .api import video_stream as video_router
from .api import auth as auth_router
from .api import map as map_router
from .api import users as users_router
from .api import chatbot as chatbot_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    # Full schema setup (tables, indexes, hypertable, retention, bootstrap admin): the API is
    # self-sufficient even when started without the compose command.
    initialize_database()
    yield


app = FastAPI(
    title="Smart Traffic Backend",
    version="0.2.0",
    lifespan=lifespan,
    docs_url="/docs" if API_DOCS_ENABLED else None,
    redoc_url="/redoc" if API_DOCS_ENABLED else None,
    openapi_url="/openapi.json" if API_DOCS_ENABLED else None,
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(RequestSanityMiddleware)


@app.exception_handler(DataError)
async def _data_error(_request: Request, _exc: DataError):
    # Values the database refuses (e.g. NUL characters) are a client error, not a crash.
    return JSONResponse(status_code=400, content={"detail": "Invalid data in the request"})


@app.exception_handler(ValueError)
async def _value_error(_request: Request, exc: ValueError):
    if "NUL" in str(exc):  # psycopg2: "A string literal cannot contain NUL (0x00) characters."
        return JSONResponse(status_code=400, content={"detail": "Invalid data in the request"})
    raise exc
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def read_root():
    return {"message": "Bienvenue dans le système de surveillance du trafic!"}


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}


# ---------- ROUTERS ----------
app.include_router(routes_router.router)       # CRUD routes
app.include_router(cameras_router.router)      # caméras + live on/off
app.include_router(video_router.router)        # /stream/{camera_code}
app.include_router(auth_router.router)         # login / signup / logout
app.include_router(map_router.router)          # map + path
app.include_router(users_router.router)        # users
app.include_router(chatbot_router.router)      # chatbot

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
