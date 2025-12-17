# backend/workers/camera_worker.py
import threading
import time
from collections import deque
import numpy as np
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

# Lissage (stabilité de congestion)
SMOOTH_WINDOW = 10
HISTORY = {}  # camera_code -> deque[(count, occ)]

# ROI route (OPTIONNEL si tu veux le définir à la main par caméra)
# Sinon fallback automatique (bas de l’image)
ROAD_ROIS = {
    # "CAM001": [(x1,y1),(x2,y2),(x3,y3),(x4,y4)],
}
ROAD_MASK_CACHE = {}  # (camera_code, h, w) -> mask

DETECTOR = YoloVehicleDetector(
    model_path="yolov8n.pt",
    conf=0.25,
    imgsz=960,
    min_box_area=900
)
LOCK = threading.Lock()
# Lissage de l'occupation (par caméra)
OCC_EMA: Dict[str, float] = {}
OCC_ALPHA = 0.25  # 0.2-0.3 = stable (plus petit = plus lisse)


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

def get_road_mask(camera_code: str, frame) -> "np.ndarray":
    h, w = frame.shape[:2]
    key = (camera_code, h, w)
    if key in ROAD_MASK_CACHE:
        return ROAD_MASK_CACHE[key]

    mask = np.zeros((h, w), dtype=np.uint8)

    # 1) ROI manuel si défini
    if camera_code in ROAD_ROIS and ROAD_ROIS[camera_code]:
        pts = np.array([ROAD_ROIS[camera_code]], dtype=np.int32)
        cv2.fillPoly(mask, pts, 255)
    else:
        # 2) Fallback automatique: bas de l’image (souvent la route)
        y0 = int(h * 0.45)
        cv2.rectangle(mask, (0, y0), (w - 1, h - 1), 255, -1)

    ROAD_MASK_CACHE[key] = mask
    return mask


def filter_detections_to_road(detections, road_mask):
    # Garde seulement les detections dont le centre est dans la route
    h, w = road_mask.shape[:2]
    kept = []
    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        cx = int((x1 + x2) / 2)
        cy = int((y1 + y2) / 2)
        if 0 <= cx < w and 0 <= cy < h and road_mask[cy, cx] > 0:
            kept.append(det)
    return kept


def occupancy_ratio_on_road(frame, detections, road_mask) -> float:
    # Occ = surface unique des bbox ∩ route / surface route
    road_area = float((road_mask > 0).sum())
    if road_area <= 0:
        return 0.0

    occ_mask = np.zeros_like(road_mask, dtype=np.uint8)

    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(road_mask.shape[1] - 1, x2)
        y2 = min(road_mask.shape[0] - 1, y2)
        if x2 <= x1 or y2 <= y1:
            continue
        cv2.rectangle(occ_mask, (x1, y1), (x2, y2), 255, -1)

    occ_on_road = cv2.bitwise_and(occ_mask, road_mask)
    occ_area = float((occ_on_road > 0).sum())
    return min(occ_area / road_area, 1.0)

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

    road_mask = get_road_mask(camera_code, frame)

    detections = DETECTOR.detect_vehicles(frame)
    detections = filter_detections_to_road(detections, road_mask)

    occ = occupancy_ratio_on_road(frame, detections, road_mask)

    # Lissage: évite low/medium qui saute
    hist = HISTORY.setdefault(camera_code, deque(maxlen=SMOOTH_WINDOW))
    hist.append((len(detections), occ))

    avg_count = sum(c for c, _ in hist) / len(hist)
    avg_occ = sum(o for _, o in hist) / len(hist)

    congestion_level, _ = compute_congestion_level(int(round(avg_count)), avg_occ)
    vehicle_count = len(detections)  # pour affichage des bbox réelles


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
            occupancy_ratio=avg_occ,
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

def occupancy_ratio_from_detections(frame, detections) -> float:
    h, w = frame.shape[:2]
    if h == 0 or w == 0:
        return 0.0
    total = 0
    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        bw = max(0, x2 - x1)
        bh = max(0, y2 - y1)
        total += bw * bh
    return total / float(w * h)


def main():
    print("[WORKER] Starting (auto-live active cameras)...")
    refresh_live_cameras_from_db()
    t = threading.Thread(target=metrics_loop, daemon=True)
    t.start()

    while True:
        time.sleep(2)


if __name__ == "__main__":
    main()
