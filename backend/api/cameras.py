# backend/api/cameras.py
import asyncio
import base64

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import tuple_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Camera, Route, TrafficMetric, VehicleDetection
from ..schemas.camera_schemas import CameraCreate, CameraUpdate, CameraResponse, CameraFrame
from ..services.redis_camera_service import (
    get_latest_frame,
    get_latest_frames_bulk,
    get_latest_annotated_jpeg,
)
from ..messaging.rabbitmq_camera import publish_camera_command

router = APIRouter(prefix="/cameras", tags=["cameras"])

BLANK_JPG = base64.b64decode(
    b"/9j/4AAQSkZJRgABAQAAAQABAAD/2wCEAAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQH/wAARCAAIAAgDAREAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAf/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAAAAL/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwCkA//Z"
)

# =========================
# MJPEG annotated stream (YOLO)
# =========================
async def mjpeg_generator(camera_code: str):
    while True:
        jpg = get_latest_annotated_jpeg(camera_code) or BLANK_JPG
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
        )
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

    codes = [c.camera_code for c in cameras]
    frames = get_latest_frames_bulk(codes)

    result: List[CameraResponse] = []
    for camera in cameras:
        frame = frames.get(camera.camera_code)

        result.append(
            CameraResponse(
                id=camera.id,
                camera_code=camera.camera_code,
                name=camera.name,
                route_id=camera.route_id,
                source_type=camera.source_type,
                source_url=camera.source_url,
                is_active=camera.is_active,
                location_lat=camera.location_lat,
                location_lon=camera.location_lon,
                congestion_level=frame.congestion_level if frame else "N/A",
                vehicle_count=frame.vehicle_count if frame else 0,
                avg_speed_kmh=frame.avg_speed_kmh if frame else 0.0,
            )
        )
    return result


def _camera_response_with_metrics(camera: Camera) -> CameraResponse:
    frame = get_latest_frame(camera.camera_code)
    return CameraResponse(
        id=camera.id,
        camera_code=camera.camera_code,
        name=camera.name,
        route_id=camera.route_id,
        source_type=camera.source_type,
        source_url=camera.source_url,
        is_active=camera.is_active,
        location_lat=getattr(camera, "location_lat", None),
        location_lon=getattr(camera, "location_lon", None),
        congestion_level=frame.congestion_level if frame else "N/A",
        vehicle_count=frame.vehicle_count if frame else 0,
        avg_speed_kmh=frame.avg_speed_kmh if frame else 0.0,
    )


# =========================
# GET / UPDATE / DELETE BY camera_code
# =========================
@router.get("/{camera_code}", response_model=CameraResponse)
def get_camera(camera_code: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    return _camera_response_with_metrics(camera)


@router.put("/{camera_code}", response_model=CameraResponse)
def update_camera(camera_code: str, payload: CameraUpdate, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

    # Pydantic v2: model_dump (dict reste un alias mais deprecated)
    data = payload.model_dump(exclude_unset=True)
    if not data:
        return _camera_response_with_metrics(camera)

    if "route_id" in data and data["route_id"] is not None:
        route = db.query(Route).filter(Route.id == data["route_id"]).first()
        if not route:
            raise HTTPException(status_code=400, detail="Route not found")

    for key, value in data.items():
        setattr(camera, key, value)

    try:
        db.commit()
        db.refresh(camera)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Database error while updating camera")

    return _camera_response_with_metrics(camera)


@router.delete("/{camera_code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_camera(camera_code: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

    try:
        # Minimiser les races avec le worker (qui peut encore écrire des métriques)
        camera.is_active = False
        db.commit()
        db.refresh(camera)

        metric_keys = (
            db.query(
                TrafficMetric.route_id.label("route_id"),
                TrafficMetric.timestamp.label("metric_timestamp"),
            )
            .filter(TrafficMetric.camera_id == camera.id)
            .subquery()
        )

        # Supprimer d'abord les detections liées aux métriques de cette caméra
        db.query(VehicleDetection).filter(
            tuple_(VehicleDetection.route_id, VehicleDetection.metric_timestamp).in_(
                db.query(metric_keys.c.route_id, metric_keys.c.metric_timestamp)
            )
        ).delete(synchronize_session=False)

        (
            db.query(TrafficMetric)
            .filter(TrafficMetric.camera_id == camera.id)
            .delete(synchronize_session=False)
        )
        db.delete(camera)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Camera cannot be deleted because it is referenced by other records",
        )
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Database error while deleting camera")

    return None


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
        location_lat=camera.location_lat,
        location_lon=camera.location_lon,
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
        location_lat=new_camera.location_lat,
        location_lon=new_camera.location_lon,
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
