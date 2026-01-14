import os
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


@router.get("/stream/{camera_code}")
def stream_camera(camera_code: str):
  
    frame = get_latest_frame(camera_code)

    if frame is None:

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
