import asyncio
import base64
import logging

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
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
    get_latest_raw_jpeg,
)
from .deps import require_admin

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/cameras", tags=["cameras"])

BLANK_JPG = base64.b64decode(
    b"/9j/4AAQSkZJRgABAQAAAQABAAD/2wCEAAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQH/wAARCAAIAAgDAREAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAf/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAAAAL/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwCkA//Z"
)

async def mjpeg_generator(camera_code: str):
    while True:
        jpg = await asyncio.to_thread(get_latest_annotated_jpeg, camera_code) or BLANK_JPG
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
        )
        await asyncio.sleep(0.05)


async def raw_mjpeg_generator(camera_code: str):
    while True:
        jpg = await asyncio.to_thread(get_latest_raw_jpeg, camera_code) or BLANK_JPG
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


@router.get("/{camera_code}/raw-stream")
def raw_stream(camera_code: str):
    return StreamingResponse(
        raw_mjpeg_generator(camera_code),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@router.get("/{camera_code}/latest-jpeg")
def latest_jpeg(camera_code: str):
    jpg = get_latest_annotated_jpeg(camera_code) or BLANK_JPG
    return Response(content=jpg, media_type="image/jpeg")


def _to_response(camera: Camera, frame: Optional[CameraFrame]) -> CameraResponse:
    """Camera row + the latest live metrics from Redis (N/A when the worker has not reported yet)."""
    return CameraResponse(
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


@router.get("/", response_model=List[CameraResponse])
def list_cameras(db: Session = Depends(get_db)):
    cameras = db.query(Camera).order_by(Camera.id).all()
    frames = get_latest_frames_bulk([c.camera_code for c in cameras])
    return [_to_response(camera, frames.get(camera.camera_code)) for camera in cameras]


def _camera_response_with_metrics(camera: Camera) -> CameraResponse:
    return _to_response(camera, get_latest_frame(camera.camera_code))



@router.get("/{camera_code}", response_model=CameraResponse)
def get_camera(camera_code: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    return _camera_response_with_metrics(camera)


@router.put("/{camera_code}", response_model=CameraResponse)
def update_camera(
    camera_code: str, payload: CameraUpdate, db: Session = Depends(get_db), _admin=Depends(require_admin)
):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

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
def delete_camera(camera_code: str, db: Session = Depends(get_db), _admin=Depends(require_admin)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

    try:
        metric_keys = (
            db.query(
                TrafficMetric.route_id.label("route_id"),
                TrafficMetric.timestamp.label("metric_timestamp"),
            )
            .filter(TrafficMetric.camera_id == camera.id)
            .subquery()
        )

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



@router.post("/", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(camera: CameraCreate, db: Session = Depends(get_db), _admin=Depends(require_admin)):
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

    return _to_response(new_camera, None)



def _set_live(camera_code: str, is_active: bool, db: Session) -> dict:
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

    # The worker processes every active camera and reloads the camera table every few seconds.
    camera.is_active = is_active
    db.commit()
    logger.info("Camera %s set %s", camera_code, "active" if is_active else "inactive")
    return {"status": "APPLIED", "camera_code": camera_code, "is_active": is_active}


@router.post("/{camera_code}/start-live", status_code=status.HTTP_202_ACCEPTED)
def start_live(camera_code: str, db: Session = Depends(get_db), _admin=Depends(require_admin)):
    return _set_live(camera_code, True, db)


@router.post("/{camera_code}/stop-live", status_code=status.HTTP_202_ACCEPTED)
def stop_live(camera_code: str, db: Session = Depends(get_db), _admin=Depends(require_admin)):
    return _set_live(camera_code, False, db)


@router.get("/{camera_code}/latest-frame", response_model=CameraFrame)
def latest_frame(camera_code: str):
    frame = get_latest_frame(camera_code)
    if not frame:
        raise HTTPException(status_code=404, detail=f"No frame for camera {camera_code}")
    return frame
