# backend/main.py

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .database import init_db
from .config.settings import STATIC_DIR, CORS_ORIGINS
from .api import routes as routes_router
from .api import cameras as cameras_router
from .api import video_stream as video_router

app = FastAPI(
    title="Smart Traffic Backend",
    version="0.1.0",
)

# ---------- CORS ----------
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- STATIC (vidéos, images, etc.) ----------
app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static",
)


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/")
def read_root():
    return {"message": "Bienvenue dans le système de surveillance du trafic!"}


# ---------- ROUTERS ----------
app.include_router(routes_router.router)       # CRUD routes
app.include_router(cameras_router.router)      # caméras + commandes
app.include_router(video_router.router)        # /stream/{camera_code}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
    app.mount("/static", StaticFiles(directory="static"), name="static")