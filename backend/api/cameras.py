# backend/api/cameras.py
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Camera
from ..schemas.camera_schemas import CameraFrame
from ..messaging.rabbitmq_camera import publish_camera_command
from ..services.redis_camera_service import get_latest_frame

router = APIRouter(
    prefix="/cameras",
    tags=["cameras"],
)


@router.get("/", response_model=List[dict])
def list_cameras(db: Session = Depends(get_db)):
    cameras = db.query(Camera).order_by(Camera.id).all()
    return [
        {
            "id": c.id,
            "camera_code": c.camera_code,
            "name": c.name,
            "route_id": c.route_id,
            "source_type": c.source_type,
            "source_url": c.source_url,
            "is_active": c.is_active,
        }
        for c in cameras
    ]


@router.get("/{camera_code}", response_model=dict)
def get_camera(camera_code: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera {camera_code} not found")
    return {
        "id": camera.id,
        "camera_code": camera.camera_code,
        "name": camera.name,
        "route_id": camera.route_id,
        "source_type": camera.source_type,
        "source_url": camera.source_url,
        "is_active": camera.is_active,
    }


@router.post("/{camera_code}/start-live", status_code=status.HTTP_202_ACCEPTED)
def start_live(camera_code: str):
    publish_camera_command(camera_code, "start_stream")
    return {"status": "QUEUED", "camera_code": camera_code, "message": "Live stream requested"}


@router.post("/{camera_code}/stop-live", status_code=status.HTTP_202_ACCEPTED)
def stop_live(camera_code: str):
    publish_camera_command(camera_code, "stop_stream")
    return {"status": "QUEUED", "camera_code": camera_code, "message": "Live stop requested"}


@router.post("/{camera_code}/snapshot", status_code=status.HTTP_202_ACCEPTED)
def snapshot(camera_code: str):
    publish_camera_command(camera_code, "snapshot")
    return {"status": "QUEUED", "camera_code": camera_code, "message": "Snapshot requested"}


@router.get("/{camera_code}/latest-frame", response_model=CameraFrame)
def latest_frame(camera_code: str):
    frame = get_latest_frame(camera_code)
    if not frame:
        raise HTTPException(status_code=404, detail=f"No frame for camera {camera_code}")
    return frame
