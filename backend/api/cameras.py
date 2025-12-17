# backend/api/cameras.py
import asyncio
import numpy as np
import cv2
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Camera, Route
from ..schemas.camera_schemas import CameraCreate, CameraUpdate, CameraResponse, CameraFrame
from ..services.redis_camera_service import get_latest_frame, get_latest_annotated_jpeg
from ..messaging.rabbitmq_camera import publish_camera_command

router = APIRouter(prefix="/cameras", tags=["cameras"])


# =========================
# MJPEG annotated stream (YOLO)
# =========================
async def mjpeg_generator(camera_code: str):
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    ok, b = cv2.imencode(".jpg", blank)
    blank_jpg = b.tobytes() if ok else b""

    while True:
        jpg = get_latest_annotated_jpeg(camera_code) or blank_jpg
        yield (b"--frame\r\n"
               b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n")
        await asyncio.sleep(0.05)

@router.get("/{camera_code}/annotated-stream")
def annotated_stream(camera_code: str):
    return StreamingResponse(
        mjpeg_generator(camera_code),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


# =========================
# LIST CAMERAS WITH METRICS
# =========================
@router.get("/", response_model=List[CameraResponse])
def list_cameras(db: Session = Depends(get_db)):
    cameras = db.query(Camera).order_by(Camera.id).all()
    result: List[CameraResponse] = []

    for camera in cameras:
        frame = get_latest_frame(camera.camera_code)

        result.append(
            CameraResponse(
                id=camera.id,
                camera_code=camera.camera_code,
                name=camera.name,
                route_id=camera.route_id,
                source_type=camera.source_type,
                source_url=camera.source_url,
                is_active=camera.is_active,
                congestion_level=frame.congestion_level if frame else "N/A",
                vehicle_count=frame.vehicle_count if frame else 0,
                avg_speed_kmh=frame.avg_speed_kmh if frame else 0.0,
            )
        )

    return result


# =========================
# CREATE CAMERA
# =========================
@router.post("/", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(camera: CameraCreate, db: Session = Depends(get_db)):
    if db.query(Camera).filter(Camera.camera_code == camera.camera_code).first():
        raise HTTPException(status_code=400, detail="Camera code already exists")

    route = db.query(Route).filter(Route.id == camera.route_id).first()
    if not route:
        raise HTTPException(status_code=400, detail="Route not found")

    new_camera = Camera(
        camera_code=camera.camera_code,
        name=camera.name,
        route_id=camera.route_id,
        source_type=camera.source_type,
        source_url=camera.source_url,
        is_active=camera.is_active,
    )

    db.add(new_camera)
    db.commit()
    db.refresh(new_camera)

    # ⚠️ IMPORTANT: Ne pas bloquer ici si RabbitMQ est KO
    # On garde start-live via endpoints dédiés (boutons start/stop).
    # Si tu veux auto-live => c'est le worker qui le fait via is_active=True.

    return CameraResponse(
        id=new_camera.id,
        camera_code=new_camera.camera_code,
        name=new_camera.name,
        route_id=new_camera.route_id,
        source_type=new_camera.source_type,
        source_url=new_camera.source_url,
        is_active=new_camera.is_active,
        congestion_level="N/A",
        vehicle_count=0,
        avg_speed_kmh=0.0,
    )


# =========================
# START / STOP LIVE (RabbitMQ)
# =========================
@router.post("/{camera_code}/start-live", status_code=status.HTTP_202_ACCEPTED)
def start_live(camera_code: str):
    publish_camera_command(camera_code, "start_stream")
    return {"status": "QUEUED", "camera_code": camera_code}

@router.post("/{camera_code}/stop-live", status_code=status.HTTP_202_ACCEPTED)
def stop_live(camera_code: str):
    publish_camera_command(camera_code, "stop_stream")
    return {"status": "QUEUED", "camera_code": camera_code}


# =========================
# LATEST FRAME
# =========================
@router.get("/{camera_code}/latest-frame", response_model=CameraFrame)
def latest_frame(camera_code: str):
    frame = get_latest_frame(camera_code)
    if not frame:
        raise HTTPException(status_code=404, detail=f"No frame for camera {camera_code}")
    return frame
