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
    if camera_code in CAPTURES:
        cap = CAPTURES[camera_code]
        if cap.isOpened():
            return cap
        cap.release()
        del CAPTURES[camera_code]

    db = SessionLocal()
    try:
        row = (
            db.query(Camera.source_type, Camera.source_url)
            .filter(Camera.camera_code == camera_code)
            .first()
        )
    finally:
        db.close()

    if not row:
        raise RuntimeError(f"Camera {camera_code} not found in DB")

    source_type, source_url = row
    resolved = _resolve_source(source_type, source_url)

    # Windows + mp4 : CAP_FFMPEG aide souvent
    cap = cv2.VideoCapture(resolved, cv2.CAP_FFMPEG)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video for {camera_code} at {resolved}")

    CAPTURES[camera_code] = cap
    return cap


def load_active_cameras_into_live():
    db = SessionLocal()
    try:
        rows = db.query(Camera.camera_code).filter(Camera.is_active == True).all()
    finally:
        db.close()

    with LOCK:
        for (code,) in rows:
            LIVE_CAMERAS.add(code)


def process_camera_once(camera_code: str):
    cap = open_capture_for_camera(camera_code)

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
        row = (
            db.query(Camera.route_id, Camera.id, Camera.source_url)
            .filter(Camera.camera_code == camera_code)
            .first()
        )
        if not row:
            return

        route_id, camera_id, video_filename = row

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
        video_filename=video_filename,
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
            load_active_cameras_into_live()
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
    load_active_cameras_into_live()
    t = threading.Thread(target=metrics_loop, daemon=True)
    t.start()

    while True:
        time.sleep(2)


if __name__ == "__main__":
    main()
