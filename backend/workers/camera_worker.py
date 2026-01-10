# backend/workers/camera_worker.py
import math
import os
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Dict, Deque, Tuple, List, Any

import cv2
import numpy as np

from ..config.settings import VIDEO_BASE_PATH
from ..database import SessionLocal
from ..models import Camera
from ..analysis.yolo_detector import YoloVehicleDetector
from ..analysis.metrics_builder import build_metric_and_detections, compute_congestion_level
from ..schemas.camera_schemas import CameraFrame
from ..services.redis_camera_service import store_latest_frame, store_latest_annotated_jpeg

# --- camera config cache ---
CAMERA_CONFIG: Dict[str, Dict[str, Any]] = {}  # code -> {route_id,camera_id,source_type,source_url,is_active}

# --- DB write throttling ---
DB_WRITE_EVERY_SEC = float(os.getenv("DB_WRITE_EVERY_SEC", "1.0"))
LAST_DB_WRITE: Dict[str, float] = {}

# -------------------------
# Globals (shared state)
# -------------------------
LIVE_CAMERAS = set()
CAPTURES: Dict[str, cv2.VideoCapture] = {}
CAPTURE_SOURCES: Dict[str, str] = {}

LOCK = threading.Lock()

# -------------------------
# Congestion smoothing
# -------------------------
SMOOTH_WINDOW = 10
HISTORY: Dict[str, Deque[Tuple[int, float]]] = {}  # camera_code -> deque[(count, occ)]

# -------------------------
# Road ROI (optional per camera)
# -------------------------
ROAD_ROIS: Dict[str, List[Tuple[int, int]]] = {
    # "CAM001": [(x1,y1),(x2,y2),(x3,y3),(x4,y4)],
}
ROAD_MASK_CACHE: Dict[Tuple[str, int, int], np.ndarray] = {}

# -------------------------
# YOLO detector
# -------------------------
YOLO_MODEL_PATH = os.getenv("YOLO_MODEL_PATH", "yolov8s.pt")
if YOLO_MODEL_PATH.startswith("/") and not Path(YOLO_MODEL_PATH).exists():

    YOLO_MODEL_PATH = "yolov8s.pt"

DETECTOR = YoloVehicleDetector(
    model_path=YOLO_MODEL_PATH,
    conf=0.35,
    imgsz=640,
    min_box_area=250,
)

# -------------------------
# Helpers
# -------------------------
def _resolve_source(source_type: str, source_url: str) -> str:
    """
    local:
      - absolute -> keep
      - "static/..." -> cwd/static/...
      - "cam1.mp4" -> VIDEO_BASE_PATH/cam1.mp4
    rtsp/http:
      - return raw url
    """
    if not source_url:
        return ""

    if source_type in ("rtsp", "http", "https"):
        return source_url

    p = Path(source_url)
    if p.is_absolute():
        return str(p)

    norm = source_url.replace("\\", "/")
    if norm.startswith("static/"):
        return str(Path.cwd() / norm)

    return str(Path(VIDEO_BASE_PATH) / source_url)


def draw_detections(frame, detections, vehicle_count: int, congestion_level: str):
    out = frame.copy()

    # cv2.putText(out, f"Vehicles: {vehicle_count}", (14, 28),
    #             cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    # cv2.putText(out, f"Congestion: {congestion_level}", (14, 56),
    #             cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        label = det["type"]
        conf = det["confidence"]
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(out, f"{label} {conf:.2f}", (x1, max(20, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

    return out


def get_capture_for_camera(camera_code: str, resolved_source: str) -> cv2.VideoCapture:
    """
    ✅ Fix CRUD: si source_url change dans la DB, on recrée le VideoCapture.
    """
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

        # cleanup captures
        for code in list(CAPTURES.keys()):
            if code not in active:
                try:
                    CAPTURES[code].release()
                except Exception:
                    pass
                CAPTURES.pop(code, None)
                CAPTURE_SOURCES.pop(code, None)

        # cleanup smoothing and caches
        for code in list(HISTORY.keys()):
            if code not in active:
                HISTORY.pop(code, None)

        for key in list(ROAD_MASK_CACHE.keys()):
            cam_code, _, _ = key
            if cam_code not in active:
                ROAD_MASK_CACHE.pop(key, None)

        # cleanup DB timers
        for code in list(LAST_DB_WRITE.keys()):
            if code not in active:
                LAST_DB_WRITE.pop(code, None)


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
    # thread-safe read of cached config
    with LOCK:
        cfg = CAMERA_CONFIG.get(camera_code)

    if not cfg or not cfg.get("is_active"):
        return

    route_id = cfg["route_id"]
    camera_id = cfg["camera_id"]
    source_type = cfg["source_type"]
    source_url = cfg["source_url"]

    resolved = _resolve_source(source_type, source_url)
    cap = get_capture_for_camera(camera_code, resolved_source=resolved)

    ok, frame = cap.read()
    if not ok:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ok, frame = cap.read()
        if not ok:
            print(f"[WORKER] Cannot read frame for {camera_code}")
            return

    start_t = time.time()

    # 1) Road ROI
    road_mask = get_road_mask(camera_code, frame)

    # 2) YOLO detections + filter road
    detections = DETECTOR.detect_vehicles(frame)
    detections = filter_detections_to_road(detections, road_mask)

    # 3) Occupancy on road
    occ = occupancy_ratio_on_road(detections, road_mask)

    # 4) Smoothing (count + occ)
    hist = HISTORY.setdefault(camera_code, deque(maxlen=SMOOTH_WINDOW))
    hist.append((len(detections), occ))

    avg_count = sum(c for c, _ in hist) / len(hist)
    avg_occ = sum(o for _, o in hist) / len(hist)

    congestion_level, congestion_score = compute_congestion_level(
        int(round(avg_count)),
        avg_occ,
    )

    vehicle_count = len(detections)
    annotated = draw_detections(frame, detections, vehicle_count, congestion_level)

    ok_jpg, buf = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if ok_jpg:
        store_latest_annotated_jpeg(camera_code, buf.tobytes())

    processing_time = time.time() - start_t
    timestamp = datetime.utcnow()

    # --- realtime catch-up ---
    fps_src = cap.get(cv2.CAP_PROP_FPS)
    if not fps_src or not math.isfinite(fps_src) or fps_src <= 1:
        fps_src = 25.0
    target_dt = 1.0 / float(fps_src)

    if processing_time > target_dt:
        frames_to_skip = int(processing_time / target_dt)
        for _ in range(frames_to_skip):
            cap.grab()

    # --- DB throttle ---
    now_sec = time.time()
    last_write = LAST_DB_WRITE.get(camera_code, 0.0)
    should_write_db = (now_sec - last_write) >= DB_WRITE_EVERY_SEC

    if should_write_db:
        db = SessionLocal()
        try:
            # stocker les bbox seulement si trafic vraiment élevé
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
        except Exception as e:
            db.rollback()
            print(f"[WORKER] DB error {camera_code}: {e}")
        finally:
            db.close()

    # --- realtime payload to redis ---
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
    print(
        f"[WORKER] OK {camera_code} vehicles={vehicle_count} occ={occ:.3f} "
        f"avg_occ={avg_occ:.3f} cong={congestion_level}"
    )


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

        time.sleep(0.01)


def main():
    print("[WORKER] Starting (auto-live active cameras)...")
    refresh_live_cameras_from_db()
    t = threading.Thread(target=metrics_loop, daemon=True)
    t.start()

    while True:
        time.sleep(2)


if __name__ == "__main__":
    main()
