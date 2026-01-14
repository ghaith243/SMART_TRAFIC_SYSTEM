from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from ..services.redis_camera_service import get_latest_frame
from ..config.settings import VIDEO_BASE_PATH

router = APIRouter(
    tags=["video-stream"],
)


def iter_video_file(path: str):
   
    def _gen():
        while True:
            with open(path, "rb") as f:
                chunk = f.read(1024 * 1024)  # 1 MB
                while chunk:
                    yield chunk
                    chunk = f.read(1024 * 1024)
    return _gen()

def _resolve_video_path(filename: str) -> str:
    if not filename:
        return ""

    path = Path(filename)
    candidates = [
        path,
        Path(VIDEO_BASE_PATH) / filename,
        Path(VIDEO_BASE_PATH) / path.name,
    ]

    if "videos" in path.parts:
        idx = path.parts.index("videos")
        if idx < len(path.parts) - 1:
            candidates.append(Path(VIDEO_BASE_PATH) / Path(*path.parts[idx + 1 :]))

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    return ""


@router.get("/stream/{camera_code}")
def stream_camera(camera_code: str):
  
    frame = get_latest_frame(camera_code)

    if frame is None:

        filename = "default_traffic.mp4"
    else:
        filename = frame.video_filename

    file_path = _resolve_video_path(filename)
    if not file_path:
        file_path = _resolve_video_path("default_traffic.mp4")

    if not file_path:
        raise HTTPException(status_code=404, detail=f"Video file not found: {filename}")

    return StreamingResponse(
        iter_video_file(file_path),
        media_type="video/mp4",
    )
