import logging
import math
import os
import threading
import time
from collections import deque
from pathlib import Path
from typing import Dict, Deque, Tuple, List, Any

import cv2
import numpy as np
from sqlalchemy.exc import IntegrityError

from .sources import resolve_source as _resolve_source
from ..logging_config import configure_logging
from ..database import SessionLocal
from ..models import Camera
from ..analysis.yolo_detector import YoloVehicleDetector
from ..analysis.metrics_builder import build_metric_and_detections, compute_congestion_level
from ..schemas.camera_schemas import CameraFrame
from ..services.redis_camera_service import (
    store_latest_frame,
    store_latest_annotated_jpeg,
    store_latest_raw_jpeg,
)
from backend.utils.clock import utcnow

logger = logging.getLogger("camera_worker")

# camera config cache 
CAMERA_CONFIG: Dict[str, Dict[str, Any]] = {}  

# DB write throttling
DB_WRITE_EVERY_SEC = float(os.getenv("DB_WRITE_EVERY_SEC", "1.0"))
LAST_DB_WRITE: Dict[str, float] = {}

LIVE_CAMERAS = set()
CAPTURES: Dict[str, cv2.VideoCapture] = {}
CAPTURE_SOURCES: Dict[str, str] = {}

LOCK = threading.Lock()

# Cameras whose source cannot be opened are retried after a delay instead of on every loop.
OPEN_RETRY_SEC = float(os.getenv("CAMERA_OPEN_RETRY_SEC", "10"))
OPEN_FAILED_AT: Dict[str, float] = {}


SMOOTH_WINDOW = 10
HISTORY: Dict[str, Deque[Tuple[int, float]]] = {}  


ROAD_ROIS: Dict[str, List[Tuple[int, int]]] = {
}
ROAD_MASK_CACHE: Dict[Tuple[str, int, int], np.ndarray] = {}

# YOLO detector
YOLO_MODEL_PATH = os.getenv("YOLO_MODEL_PATH", "yolov8s.pt")
if YOLO_MODEL_PATH.startswith("/") and not Path(YOLO_MODEL_PATH).exists():

    YOLO_MODEL_PATH = "yolov8s.pt"

DETECTOR = YoloVehicleDetector(
    model_path=YOLO_MODEL_PATH,
    conf=0.35,
    imgsz=640,
    min_box_area=250,
)


def draw_detections(frame, detections, vehicle_count: int, congestion_level: str):
    out = frame.copy()


    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        label = det["type"]
        conf = det["confidence"]
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(out, f"{label} {conf:.2f}", (x1, max(20, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

    return out


def get_capture_for_camera(camera_code: str, resolved_source: str) -> cv2.VideoCapture:
   
    with LOCK:
        existing = CAPTURES.get(camera_code)
        existing_source = CAPTURE_SOURCES.get(camera_code)

        if existing is not None and existing.isOpened() and existing_source == resolved_source:
            return existing

        if existing is not None:
            try:
                existing.release()
            except Exception:
                pass
            CAPTURES.pop(camera_code, None)
            CAPTURE_SOURCES.pop(camera_code, None)

        cap = cv2.VideoCapture(resolved_source, cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video for {camera_code} at {resolved_source}")

        CAPTURES[camera_code] = cap
        CAPTURE_SOURCES[camera_code] = resolved_source
        return cap


def refresh_live_cameras_from_db():
    db = SessionLocal()
    try:
        rows = (
            db.query(
                Camera.camera_code,
                Camera.route_id,
                Camera.id,
                Camera.source_type,
                Camera.source_url,
                Camera.is_active,
            )
            .all()
        )
    finally:
        db.close()

    with LOCK:
        CAMERA_CONFIG.clear()

        active = set()
        for code, route_id, camera_id, source_type, source_url, is_active in rows:
            CAMERA_CONFIG[code] = {
                "route_id": route_id,
                "camera_id": camera_id,
                "source_type": source_type,
                "source_url": source_url,
                "is_active": bool(is_active),
            }
            if is_active:
                active.add(code)

        LIVE_CAMERAS.clear()
        LIVE_CAMERAS.update(active)

        for code in list(CAPTURES.keys()):
            if code not in active:
                try:
                    CAPTURES[code].release()
                except Exception:
                    pass
                CAPTURES.pop(code, None)
                CAPTURE_SOURCES.pop(code, None)

        for code in list(HISTORY.keys()):
            if code not in active:
                HISTORY.pop(code, None)

        for key in list(ROAD_MASK_CACHE.keys()):
            cam_code, _, _ = key
            if cam_code not in active:
                ROAD_MASK_CACHE.pop(key, None)

        for code in list(LAST_DB_WRITE.keys()):
            if code not in active:
                LAST_DB_WRITE.pop(code, None)

        for code in list(OPEN_FAILED_AT.keys()):
            if code not in active:
                OPEN_FAILED_AT.pop(code, None)


def _forget_camera(camera_code: str) -> None:
    with LOCK:
        LIVE_CAMERAS.discard(camera_code)
        CAMERA_CONFIG.pop(camera_code, None)
        cap = CAPTURES.pop(camera_code, None)
        CAPTURE_SOURCES.pop(camera_code, None)
        HISTORY.pop(camera_code, None)
        LAST_DB_WRITE.pop(camera_code, None)
    if cap is not None:
        try:
            cap.release()
        except Exception:
            pass


def get_road_mask(camera_code: str, frame) -> np.ndarray:
    h, w = frame.shape[:2]
    key = (camera_code, h, w)
    if key in ROAD_MASK_CACHE:
        return ROAD_MASK_CACHE[key]

    mask = np.zeros((h, w), dtype=np.uint8)

    if camera_code in ROAD_ROIS and ROAD_ROIS[camera_code]:
        pts = np.array([ROAD_ROIS[camera_code]], dtype=np.int32)
        cv2.fillPoly(mask, pts, 255)
    else:
        y_top = int(h * 0.10) 
        pts = np.array([[
            (int(w * 0.05), y_top),
            (int(w * 0.95), y_top),
            (w - 1, h - 1),
            (0, h - 1),
        ]], dtype=np.int32)
        cv2.fillPoly(mask, pts, 255)

    ROAD_MASK_CACHE[key] = mask
    return mask


def filter_detections_to_road(detections, road_mask, min_overlap=0.05):
    kept = []
    H, W = road_mask.shape[:2]
    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(W, x2); y2 = min(H, y2)
        if x2 <= x1 or y2 <= y1:
            continue

        roi = road_mask[y1:y2, x1:x2]
        if roi.size and (roi > 0).mean() >= min_overlap:
            kept.append(det)
    return kept


def occupancy_ratio_on_road(detections: List[Dict[str, Any]], road_mask: np.ndarray) -> float:
    road_area = float((road_mask > 0).sum())
    if road_area <= 0:
        return 0.0

    occ_mask = np.zeros_like(road_mask, dtype=np.uint8)
    H, W = road_mask.shape[:2]

    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(W - 1, x2); y2 = min(H - 1, y2)
        if x2 <= x1 or y2 <= y1:
            continue
        cv2.rectangle(occ_mask, (x1, y1), (x2, y2), 255, -1)

    occ_on_road = cv2.bitwise_and(occ_mask, road_mask)
    occ_area = float((occ_on_road > 0).sum())
    return min(occ_area / road_area, 1.0)


def process_camera_once(camera_code: str):

    with LOCK:
        cfg = CAMERA_CONFIG.get(camera_code)

    if not cfg or not cfg.get("is_active"):
        return

    route_id = cfg["route_id"]
    camera_id = cfg["camera_id"]
    source_type = cfg["source_type"]
    source_url = cfg["source_url"]

    failed_at = OPEN_FAILED_AT.get(camera_code)
    if failed_at is not None and time.time() - failed_at < OPEN_RETRY_SEC:
        return

    resolved = _resolve_source(source_type, source_url)
    if not resolved:
        OPEN_FAILED_AT[camera_code] = time.time()
        return
    try:
        cap = get_capture_for_camera(camera_code, resolved_source=resolved)
    except RuntimeError as e:
        OPEN_FAILED_AT[camera_code] = time.time()
        logger.warning(f"{e} (retry in {OPEN_RETRY_SEC:.0f}s)")
        return
    OPEN_FAILED_AT.pop(camera_code, None)

    ok, frame = cap.read()
    if not ok:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ok, frame = cap.read()
        if not ok:
            logger.warning(f"Cannot read frame for {camera_code}")
            return

    start_t = time.time()

    road_mask = get_road_mask(camera_code, frame)

    detections = DETECTOR.detect_vehicles(frame)
    detections = filter_detections_to_road(detections, road_mask)

    occ = occupancy_ratio_on_road(detections, road_mask)

    hist = HISTORY.setdefault(camera_code, deque(maxlen=SMOOTH_WINDOW))
    hist.append((len(detections), occ))

    avg_count = sum(c for c, _ in hist) / len(hist)
    avg_occ = sum(o for _, o in hist) / len(hist)

    congestion_level, congestion_score = compute_congestion_level(
        int(round(avg_count)),
        avg_occ,
    )

    vehicle_count = len(detections)

    ok_raw, raw_buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if ok_raw:
        store_latest_raw_jpeg(camera_code, raw_buf.tobytes())

    annotated = draw_detections(frame, detections, vehicle_count, congestion_level)

    ok_jpg, buf = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if ok_jpg:
        store_latest_annotated_jpeg(camera_code, buf.tobytes())

    processing_time = time.time() - start_t
    timestamp = utcnow()

    fps_src = cap.get(cv2.CAP_PROP_FPS)
    if not fps_src or not math.isfinite(fps_src) or fps_src <= 1:
        fps_src = 25.0
    target_dt = 1.0 / float(fps_src)

    if processing_time > target_dt:
        frames_to_skip = int(processing_time / target_dt)
        for _ in range(frames_to_skip):
            cap.grab()

    now_sec = time.time()
    last_write = LAST_DB_WRITE.get(camera_code, 0.0)
    should_write_db = (now_sec - last_write) >= DB_WRITE_EVERY_SEC

    if should_write_db:
        db = SessionLocal()
        try:
            store_dets = congestion_level in ("high", "critical")

            metric, vd_list = build_metric_and_detections(
                route_id=route_id,
                camera_id=camera_id,
                timestamp=timestamp,
                detections=detections,
                processing_time=processing_time,
                occupancy_ratio=avg_occ,
                vehicle_count_for_congestion=int(round(avg_count)),
                congestion_level_override=congestion_level,
                congestion_score_override=congestion_score,
                store_detections=store_dets,
                max_detections_to_store=30,
            )

            db.add(metric)
            for vd in vd_list:
                db.add(vd)
            db.commit()
            LAST_DB_WRITE[camera_code] = now_sec
        except IntegrityError:
            # The camera (or its route) was deleted while we were streaming it: stop now instead of
            # retrying until the next refresh.
            db.rollback()
            logger.warning(f"{camera_code} was removed from the database; stopping its stream")
            _forget_camera(camera_code)
            return
        except Exception as e:
            db.rollback()
            logger.error(f"DB error {camera_code}: {e}")
        finally:
            db.close()

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not fps or not math.isfinite(fps) or fps <= 1:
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
    logger.info(
        f"OK {camera_code} vehicles={vehicle_count} occ={occ:.3f} "
        f"avg_occ={avg_occ:.3f} cong={congestion_level}"
    )


def metrics_loop():
    last_refresh = 0
    while True:
        now = time.time()

        if now - last_refresh > 5:
            try:
                refresh_live_cameras_from_db()
            except Exception as e:
                # Typically the database being down: keep the current camera set and retry later.
                logger.error(f"Cannot refresh cameras from DB: {e}")
            last_refresh = now

        if not LIVE_CAMERAS:
            time.sleep(1)
            continue

        for camera_code in list(LIVE_CAMERAS):
            try:
                process_camera_once(camera_code)
            except Exception as e:
                logger.exception(f"Error {camera_code}: {e}")

        time.sleep(0.01)


def main():
    configure_logging()
    logger.info("Starting (auto-live active cameras)...")
    # Run the loop in the main thread: if it ever dies the process exits and Docker restarts it,
    # instead of leaving a silent process that processes nothing.
    metrics_loop()


if __name__ == "__main__":
    main()
