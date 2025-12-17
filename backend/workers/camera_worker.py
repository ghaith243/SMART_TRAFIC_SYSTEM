# backend/workers/camera_worker.py
import threading
import time
from datetime import datetime
from typing import Dict
from pathlib import Path

import cv2

from ..config.settings import VIDEO_BASE_PATH
from ..database import SessionLocal
from ..models import Camera
from ..analysis.yolo_detector import YoloVehicleDetector
from ..analysis.metrics_builder import build_metric_and_detections, compute_congestion_level
from ..schemas.camera_schemas import CameraFrame
from ..services.redis_camera_service import store_latest_frame, store_latest_annotated_jpeg

LIVE_CAMERAS = set()
CAPTURES: Dict[str, cv2.VideoCapture] = {}
CAPTURE_SOURCES: Dict[str, str] = {}

DETECTOR = YoloVehicleDetector(model_path="yolov8n.pt")
LOCK = threading.Lock()


def _resolve_source(source_type: str, source_url: str) -> str:
    """
    local:
      - absolute -> tel quel
      - "static/..." -> cwd/static/...
      - "cam1.mp4" -> VIDEO_BASE_PATH/cam1.mp4
    rtsp/http:
      - renvoyer url brute
    """
    if not source_url:
        return ""

    if source_type in ("rtsp", "http", "https"):
        return source_url

    # local:
    p = Path(source_url)

    if p.is_absolute():
        return str(p)

    norm = source_url.replace("\\", "/")
    if norm.startswith("static/"):
        return str(Path.cwd() / norm)

    return str(Path(VIDEO_BASE_PATH) / source_url)


def draw_detections(frame, detections, vehicle_count: int, congestion_level: str):
    out = frame.copy()

    cv2.putText(out, f"Vehicles: {vehicle_count}", (14, 28),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.putText(out, f"Congestion: {congestion_level}", (14, 56),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        label = det["type"]
        conf = det["confidence"]
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(out, f"{label} {conf:.2f}", (x1, max(20, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

    return out


def open_capture_for_camera(camera_code: str) -> cv2.VideoCapture:
    raise RuntimeError("Use get_capture_for_camera(resolved_source=...) instead")


def get_capture_for_camera(camera_code: str, resolved_source: str) -> cv2.VideoCapture:
    with LOCK:
        existing = CAPTURES.get(camera_code)
        existing_source = CAPTURE_SOURCES.get(camera_code)

        if (
            existing is not None
            and existing.isOpened()
            and existing_source == resolved_source
        ):
            return existing

        if existing is not None:
            try:
                existing.release()
            except Exception:
                pass
            CAPTURES.pop(camera_code, None)
            CAPTURE_SOURCES.pop(camera_code, None)

        # Windows + mp4 : CAP_FFMPEG aide souvent
        cap = cv2.VideoCapture(resolved_source, cv2.CAP_FFMPEG)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video for {camera_code} at {resolved_source}")

        CAPTURES[camera_code] = cap
        CAPTURE_SOURCES[camera_code] = resolved_source
        return cap


def refresh_live_cameras_from_db():
    db = SessionLocal()
    try:
        rows = db.query(Camera.camera_code).filter(Camera.is_active == True).all()
    finally:
        db.close()

    with LOCK:
        active = {code for (code,) in rows}
        # Remplacer le set (permet de retirer caméras désactivées/supprimées)
        LIVE_CAMERAS.clear()
        LIVE_CAMERAS.update(active)

        # Nettoyer les captures qui ne sont plus actives
        for code in list(CAPTURES.keys()):
            if code not in active:
                try:
                    CAPTURES[code].release()
                except Exception:
                    pass
                CAPTURES.pop(code, None)
                CAPTURE_SOURCES.pop(code, None)


def process_camera_once(camera_code: str):
    # Lire la config caméra à chaque tick (permet de prendre en compte un update source_url)
    db = SessionLocal()
    try:
        row = (
            db.query(
                Camera.route_id,
                Camera.id,
                Camera.source_type,
                Camera.source_url,
                Camera.is_active,
            )
            .filter(Camera.camera_code == camera_code)
            .first()
        )
    finally:
        db.close()

    if not row:
        return

    route_id, camera_id, source_type, source_url, is_active = row
    if not is_active:
        return

    resolved = _resolve_source(source_type, source_url)
    cap = get_capture_for_camera(camera_code, resolved_source=resolved)

    ok, frame = cap.read()
    if not ok:
        # loop file
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ok, frame = cap.read()
        if not ok:
            print(f"[WORKER] Cannot read frame for {camera_code}")
            return

    start_t = time.time()

    detections = DETECTOR.detect_vehicles(frame)
    vehicle_count = len(detections)
    congestion_level, _ = compute_congestion_level(vehicle_count)

    annotated = draw_detections(frame, detections, vehicle_count, congestion_level)

    ok_jpg, buf = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if ok_jpg:
        store_latest_annotated_jpeg(camera_code, buf.tobytes())

    processing_time = time.time() - start_t
    timestamp = datetime.utcnow()

    db = SessionLocal()
    try:
        metric, vd_list = build_metric_and_detections(
            route_id=route_id,
            camera_id=camera_id,
            timestamp=timestamp,
            detections=detections,
            processing_time=processing_time,
        )
        db.add(metric)
        for vd in vd_list:
            db.add(vd)
        db.commit()
    finally:
        db.close()

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not fps or fps <= 1:
        fps = 25.0

    frame_payload = CameraFrame(
        camera_code=camera_code,
        route_id=route_id,
        video_filename=source_url,
        timestamp=timestamp,
        vehicle_count=vehicle_count,
        avg_speed_kmh=0.0,
        congestion_level=congestion_level,
        is_online=True,
        fps=fps,
    )

    store_latest_frame(frame_payload)
    print(f"[WORKER] OK {camera_code} vehicles={vehicle_count}")


def metrics_loop():
    last_refresh = 0
    while True:
        now = time.time()

        if now - last_refresh > 5:
            refresh_live_cameras_from_db()
            last_refresh = now

        if not LIVE_CAMERAS:
            time.sleep(1)
            continue

        for camera_code in list(LIVE_CAMERAS):
            try:
                process_camera_once(camera_code)
            except Exception as e:
                print(f"[WORKER] Error {camera_code}: {e}")

        time.sleep(0.2)


def main():
    print("[WORKER] Starting (auto-live active cameras)...")
    refresh_live_cameras_from_db()
    t = threading.Thread(target=metrics_loop, daemon=True)
    t.start()

    while True:
        time.sleep(2)


if __name__ == "__main__":
    main()
