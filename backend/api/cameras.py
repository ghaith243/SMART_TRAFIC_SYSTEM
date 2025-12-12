# backend/api/camera.py

import os
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Camera, Route
from ..schemas.camera_schemas import (
    CameraCreate,
    CameraUpdate,
    CameraResponse,
    CameraFrame,
)
from ..messaging.rabbitmq_camera import publish_camera_command
from ..services.redis_camera_service import get_latest_frame
from ..config.settings import VIDEO_BASE_PATH  # dossier des vidéos locales

router = APIRouter(
    prefix="/cameras",
    tags=["cameras"],
)


# --------- helper pour résoudre le chemin vidéo ---------
def resolve_video_path(raw_path: str) -> str:
    """
    Prend camera.source_url et renvoie un chemin disque exploitable.
      - chemin absolu (C:/.../cam1_day.mp4) -> tel quel
      - 'static/videos/cam1_day.mp4' -> os.getcwd()/static/videos/...
      - 'cam1_day.mp4' -> VIDEO_BASE_PATH / cam1_day.mp4
    """
    if not raw_path:
        return ""

    p = raw_path.replace("\\", "/")

    # chemin absolu
    if os.path.isabs(p):
        return p

    # "static/..."
    if p.startswith("static/"):
        return os.path.join(os.getcwd(), p)

    # juste le nom -> VIDEO_BASE_PATH
    return os.path.join(str(VIDEO_BASE_PATH), p)


def iter_video_file(path: str):
    """
    Lit le fichier vidéo en boucle pour simuler un flux continu.
    """
    def _gen():
        while True:
            with open(path, "rb") as f:
                chunk = f.read(1024 * 1024)  # 1 MB
                while chunk:
                    yield chunk
                    chunk = f.read(1024 * 1024)
    return _gen()


# ---------- LIST CAMERAS WITH METRICS ----------
@router.get("/", response_model=List[CameraResponse])
def list_cameras(db: Session = Depends(get_db)):
    cameras = db.query(Camera).order_by(Camera.id).all()
    result: List[CameraResponse] = []

    for camera in cameras:
        frame = get_latest_frame(camera.camera_code)

        if frame:
            congestion_level = frame.congestion_level
            vehicle_count = frame.vehicle_count
            avg_speed_kmh = frame.avg_speed_kmh
        else:
            congestion_level = "N/A"
            vehicle_count = 0
            avg_speed_kmh = 0.0

        result.append(
            CameraResponse(
                id=camera.id,
                camera_code=camera.camera_code,
                name=camera.name,
                route_id=camera.route_id,
                source_type=camera.source_type,
                source_url=camera.source_url,
                is_active=camera.is_active,
                congestion_level=congestion_level,
                vehicle_count=vehicle_count,
                avg_speed_kmh=avg_speed_kmh,
            )
        )

    return result


# ---------- GET CAMERA BY CODE ----------
@router.get("/{camera_code}", response_model=CameraResponse)
def get_camera(camera_code: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera {camera_code} not found")

    frame = get_latest_frame(camera_code)

    if frame:
        congestion_level = frame.congestion_level
        vehicle_count = frame.vehicle_count
        avg_speed_kmh = frame.avg_speed_kmh
    else:
        congestion_level = "N/A"
        vehicle_count = 0
        avg_speed_kmh = 0.0

    return CameraResponse(
        id=camera.id,
        camera_code=camera.camera_code,
        name=camera.name,
        route_id=camera.route_id,
        source_type=camera.source_type,
        source_url=camera.source_url,
        is_active=camera.is_active,
        congestion_level=congestion_level,
        vehicle_count=vehicle_count,
        avg_speed_kmh=avg_speed_kmh,
    )


# ---------- GET CAMERA BY NAME ----------
@router.get("/by-name/{camera_name}", response_model=CameraResponse)
def get_camera_by_name(camera_name: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.name == camera_name).first()
    if not camera:
        raise HTTPException(
            status_code=404,
            detail=f"Camera with name {camera_name} not found",
        )

    frame = get_latest_frame(camera.camera_code)

    if frame:
        congestion_level = frame.congestion_level
        vehicle_count = frame.vehicle_count
        avg_speed_kmh = frame.avg_speed_kmh
    else:
        congestion_level = "N/A"
        vehicle_count = 0
        avg_speed_kmh = 0.0

    return CameraResponse(
        id=camera.id,
        camera_code=camera.camera_code,
        name=camera.name,
        route_id=camera.route_id,
        source_type=camera.source_type,
        source_url=camera.source_url,
        is_active=camera.is_active,
        congestion_level=congestion_level,
        vehicle_count=vehicle_count,
        avg_speed_kmh=avg_speed_kmh,
    )


# ---------- CREATE CAMERA ----------
@router.post("/", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(camera: CameraCreate, db: Session = Depends(get_db)):
    existing_camera = db.query(Camera).filter(Camera.camera_code == camera.camera_code).first()
    if existing_camera:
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

    # pas encore de métriques → N/A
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


# ---------- UPDATE CAMERA ----------
@router.put("/{camera_code}", response_model=CameraResponse)
def update_camera(camera_code: str, camera_data: CameraUpdate, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera {camera_code} not found")

    if camera_data.name is not None:
        camera.name = camera_data.name
    if camera_data.route_id is not None:
        camera.route_id = camera_data.route_id
    if camera_data.source_type is not None:
        camera.source_type = camera_data.source_type
    if camera_data.source_url is not None:
        camera.source_url = camera_data.source_url
    if camera_data.is_active is not None:
        camera.is_active = camera_data.is_active

    db.commit()
    db.refresh(camera)

    frame = get_latest_frame(camera.camera_code)

    if frame:
        congestion_level = frame.congestion_level
        vehicle_count = frame.vehicle_count
        avg_speed_kmh = frame.avg_speed_kmh
    else:
        congestion_level = "N/A"
        vehicle_count = 0
        avg_speed_kmh = 0.0

    return CameraResponse(
        id=camera.id,
        camera_code=camera.camera_code,
        name=camera.name,
        route_id=camera.route_id,
        source_type=camera.source_type,
        source_url=camera.source_url,
        is_active=camera.is_active,
        congestion_level=congestion_level,
        vehicle_count=vehicle_count,
        avg_speed_kmh=avg_speed_kmh,
    )


# ---------- DELETE CAMERA ----------
@router.delete("/{camera_code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_camera(camera_code: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera {camera_code} not found")

    db.delete(camera)
    db.commit()

    return {"message": "Camera deleted successfully"}


# ---------- START LIVE ----------
@router.post("/{camera_code}/start-live", status_code=status.HTTP_202_ACCEPTED)
def start_live(camera_code: str):
    publish_camera_command(camera_code, "start_stream")
    return {"status": "QUEUED", "camera_code": camera_code, "message": "Live stream requested"}


# ---------- STOP LIVE ----------
@router.post("/{camera_code}/stop-live", status_code=status.HTTP_202_ACCEPTED)
def stop_live(camera_code: str):
    publish_camera_command(camera_code, "stop_stream")
    return {"status": "QUEUED", "camera_code": camera_code, "message": "Live stop requested"}


# ---------- SNAPSHOT ----------
@router.post("/{camera_code}/snapshot", status_code=status.HTTP_202_ACCEPTED)
def snapshot(camera_code: str):
    publish_camera_command(camera_code, "snapshot")
    return {"status": "QUEUED", "camera_code": camera_code, "message": "Snapshot requested"}


# ---------- LATEST FRAME ----------
@router.get("/{camera_code}/latest-frame", response_model=CameraFrame)
def latest_frame(camera_code: str):
    frame = get_latest_frame(camera_code)
    if not frame:
        raise HTTPException(status_code=404, detail=f"No frame for camera {camera_code}")
    return frame


# ---------- STREAM VIDEO FROM source_url ----------
@router.get("/{camera_code}/stream")
def stream_camera(camera_code: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera {camera_code} not found")

    video_path = resolve_video_path(camera.source_url)

    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail=f"Video file not found: {video_path}")

    return StreamingResponse(
        iter_video_file(video_path),
        media_type="video/mp4",
    )
