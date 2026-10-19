from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..services.redis_camera_service import get_latest_frame
from ..config.settings import VIDEO_BASE_PATH

router = APIRouter(
    tags=["video-stream"],
)

DEFAULT_VIDEO = "default_traffic.mp4"


def _resolve_video_path(filename: str) -> Optional[Path]:
    """Resolve a video name to a file inside VIDEO_BASE_PATH; anything outside it is refused."""
    if not filename:
        return None

    base = Path(VIDEO_BASE_PATH).resolve()
    path = Path(filename.replace("\\", "/"))
    candidates = []
    if not path.is_absolute():
        candidates.append(base / path)  # relative path (sub-folders kept)
    if "videos" in path.parts:
        idx = path.parts.index("videos")
        if idx < len(path.parts) - 1:
            candidates.append(base / Path(*path.parts[idx + 1 :]))
    candidates.append(base / path.name)  # last resort: just the file name

    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.is_relative_to(base) and resolved.is_file():
            return resolved

    return None


@router.get("/stream/{camera_code}")
def stream_camera(camera_code: str):
    frame = get_latest_frame(camera_code)
    filename = frame.video_filename if frame else DEFAULT_VIDEO

    file_path = _resolve_video_path(filename) or _resolve_video_path(DEFAULT_VIDEO)
    if not file_path:
        raise HTTPException(status_code=404, detail=f"Video file not found: {filename}")

    # FileResponse supports HTTP range requests, so the browser can seek and loop the video itself.
    return FileResponse(file_path, media_type="video/mp4")
