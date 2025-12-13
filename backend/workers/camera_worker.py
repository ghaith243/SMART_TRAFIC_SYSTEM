# backend/workers/camera_worker.py

import json
import threading
import time
from datetime import datetime
from typing import Dict
from pathlib import Path

import cv2
import pika
from pika import BlockingConnection, ConnectionParameters, PlainCredentials

from ..config.settings import (
    RABBITMQ_HOST,
    RABBITMQ_PORT,
    RABBITMQ_USER,
    RABBITMQ_PASSWORD,
    CAMERA_EXCHANGE,
    CAMERA_COMMAND_QUEUE,
    VIDEO_BASE_PATH,
)
from ..database import SessionLocal
from ..models import Camera
from ..analysis.yolo_detector import YoloVehicleDetector
from ..analysis.metrics_builder import (
    build_metric_and_detections,
    compute_congestion_level,
)
from ..schemas.camera_schemas import CameraFrame
from ..services.redis_camera_service import store_latest_frame


# Caméras en live + mapping vers VideoCapture
LIVE_CAMERAS = set()       # ex: {"cam1", "cam_day"}
CAPTURES: Dict[str, cv2.VideoCapture] = {}  # camera_code -> cv2.VideoCapture

# YOLO global (chargé une seule fois)
DETECTOR = YoloVehicleDetector(model_path="yolov8n.pt")  # adapte le chemin si besoin

LOCK = threading.Lock()


def _resolve_video_path(source_type: str, source_url: str) -> str:
    """
    Normalise le chemin vidéo:
    - si source_type == 'local' :
        * si chemin absolu -> on l'utilise tel quel
        * sinon -> on le joint à VIDEO_BASE_PATH
    - sinon (rtsp/http) -> on renvoie l'URL brute
    """
    if source_type != "local":
        return source_url

    p = Path(source_url)
    if p.is_absolute():
        return str(p)

    return str(VIDEO_BASE_PATH / source_url)


def open_capture_for_camera(camera_code: str) -> cv2.VideoCapture:
    """
    Ouvre (ou récupère) un VideoCapture pour une caméra donnée.
    Source vidéo = camera.source_url (local file ou stream).
    ⚠️ On ne manipule PLUS d'objet Camera, seulement des tuples de champs.
    """
    # Si déjà ouvert et valide -> on réutilise
    if camera_code in CAPTURES:
        cap = CAPTURES[camera_code]
        if cap.isOpened():
            return cap
        else:
            cap.release()
            del CAPTURES[camera_code]

    # Récupérer juste les champs nécessaires en tuple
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
    video_path = _resolve_video_path(source_type, source_url)

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video for camera {camera_code} at {video_path}")

    CAPTURES[camera_code] = cap
    return cap


def process_camera_once(camera_code: str):
    """
    Traite une frame pour une caméra :
      - lit une frame vidéo
      - lance YOLO
      - calcule et enregistre les métriques (DB)
      - pousse un CameraFrame dans Redis
    """
    cap = open_capture_for_camera(camera_code)

    ok, frame = cap.read()
    if not ok:
        # fin de vidéo → on remet au début pour effet boucle infinie
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ok, frame = cap.read()
        if not ok:
            print(f"[WORKER] Cannot read frame for {camera_code}")
            return

    start_t = time.time()
    detections = DETECTOR.detect_vehicles(frame)
    processing_time = time.time() - start_t
    timestamp = datetime.utcnow()

    # 🔹 Récupération route_id, camera_id, video_filename SANS objet Camera
    db = SessionLocal()
    try:
        row = (
            db.query(Camera.route_id, Camera.id, Camera.source_url)
                .filter(Camera.camera_code == camera_code)
                .first()
        )
        if not row:
            print(f"[WORKER] Camera {camera_code} not found in DB")
            return

        route_id, camera_id, video_filename = row

        # Construire TrafficMetric + VehicleDetections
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

    # 🔹 Construire le CameraFrame pour Redis (on n'utilise plus Camera ici)
    vehicle_count = len(detections)
    congestion_level, _ = compute_congestion_level(vehicle_count)

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not fps or fps <= 1:
        fps = 25.0

    frame_payload = CameraFrame(
        camera_code=camera_code,
        route_id=route_id,
        video_filename=video_filename,  # ex: "static/videos/cam1_day.mp4"
        timestamp=timestamp,
        vehicle_count=vehicle_count,
        avg_speed_kmh=0.0,
        congestion_level=congestion_level,
        is_online=True,
        fps=fps,
    )

    store_latest_frame(frame_payload)
    print(f"[WORKER] Frame processed & stored for {camera_code} (vehicles={vehicle_count})")


def handle_message(ch, method, properties, body: bytes):
    """
    Consomme les commandes RabbitMQ :
      - start_stream
      - stop_stream
      - snapshot
    """
    try:
        headers = getattr(properties, "headers", {}) or {}
        msg_type = headers.get("message_type")

        if msg_type != "command":
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        payload = json.loads(body.decode("utf-8"))
        camera_code = payload.get("cameraCode")
        command = payload.get("command")

        print(f"[WORKER] Command '{command}' for {camera_code}")

        if not camera_code:
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        if command == "start_stream":
            LIVE_CAMERAS.add(camera_code)
            try:
                process_camera_once(camera_code)
            except Exception as e:
                print(f"[WORKER] Error on initial frame for {camera_code}: {e}")

        elif command == "stop_stream":
            LIVE_CAMERAS.discard(camera_code)
            cap = CAPTURES.pop(camera_code, None)
            if cap:
                cap.release()

        elif command == "snapshot":
            try:
                process_camera_once(camera_code)
            except Exception as e:
                print(f"[WORKER] Error on snapshot for {camera_code}: {e}")

        ch.basic_ack(delivery_tag=method.delivery_tag)
    except Exception as e:
        print("[WORKER] Error:", e)
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)


def metrics_loop():
    """
    Pour chaque caméra en live, traite périodiquement une frame avec YOLO.
    Donne l'effet "live" côté métriques + Redis.
    """
    while True:
        if not LIVE_CAMERAS:
            time.sleep(1)
            continue

        for camera_code in list(LIVE_CAMERAS):
            try:
                process_camera_once(camera_code)
            except Exception as e:
                print(f"[WORKER] Error processing camera {camera_code}: {e}")
        time.sleep(1)  # 1 seconde entre deux tours


def main():
    credentials = PlainCredentials(RABBITMQ_USER, RABBITMQ_PASSWORD)
    params = ConnectionParameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        credentials=credentials,
    )
    conn: BlockingConnection = pika.BlockingConnection(params)
    channel = conn.channel()

    channel.exchange_declare(exchange=CAMERA_EXCHANGE, exchange_type="topic", durable=True)
    channel.queue_declare(queue=CAMERA_COMMAND_QUEUE, durable=True)
    channel.queue_bind(
        queue=CAMERA_COMMAND_QUEUE,
        exchange=CAMERA_EXCHANGE,
        routing_key="traffic.camera.command.#",
    )

    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=CAMERA_COMMAND_QUEUE, on_message_callback=handle_message)

    # Thread pour la mise à jour continue des métriques
    t = threading.Thread(target=metrics_loop, daemon=True)
    t.start()

    print("[WORKER] Waiting for camera commands...")
    channel.start_consuming()


if __name__ == "__main__":
    main()
