# backend/api/video_stream.py

import os
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from ..services.redis_camera_service import get_latest_frame
from ..config.settings import VIDEO_BASE_PATH

router = APIRouter(
    tags=["video-stream"],
)


def iter_video_file(path: str):
    """
    Générateur qui lit le fichier vidéo en boucle pour simuler un flux continu.
    """
    def _gen():
        while True:
            with open(path, "rb") as f:
                chunk = f.read(1024 * 1024)  # 1 MB
                while chunk:
                    yield chunk
                    chunk = f.read(1024 * 1024)
    return _gen()


@router.get("/stream/{camera_code}")
def stream_camera(camera_code: str):
    """
    Flux vidéo 'live-like' pour une caméra.
    - On récupère en Redis le dernier frame (CameraFrame)
    - On en déduit le nom du fichier vidéo
    - On renvoie un StreamingResponse sur ce fichier
    """
    frame = get_latest_frame(camera_code)

    if frame is None:
        # si aucune info en Redis → fallback
        filename = "default_traffic.mp4"
    else:
        filename = frame.video_filename

    file_path = os.path.join(str(VIDEO_BASE_PATH), filename)

    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail=f"Video file not found: {filename}")

    return StreamingResponse(
        iter_video_file(file_path),
        media_type="video/mp4",
    )
