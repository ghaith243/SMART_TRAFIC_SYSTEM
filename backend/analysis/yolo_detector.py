# backend/analysis/yolo_detector.py
from typing import List, Dict
import cv2
from ultralytics import YOLO

# Véhicules (COCO) — sans "person"
# (train est optionnel: souvent inutile en trafic routier)
VEHICLE_CLASSES = {"car", "truck", "bus", "motorcycle", "bicycle"}  # + "train" si tu veux

class YoloVehicleDetector:
    def __init__(
        self,
        model_path: str = "yolov8s.pt",   # ⭐ mieux que yolov8n pour motos/objets petits
        conf: float = 0.35,              # ↑ moins de faux positifs (si tu rates trop, baisse à 0.25)
        iou: float = 0.5,
        imgsz: int = 1280,               # ↑ mieux pour petites motos (plus lent)
        min_box_area_ratio: float = 0.001 # filtre bbox trop petites (ratio de l'image)
    ):
        self.model = YOLO(model_path)
        self.conf = conf
        self.iou = iou
        self.imgsz = imgsz
        self.min_box_area_ratio = min_box_area_ratio

        self.vehicle_class_ids = [
            cls_id for cls_id, name in self.model.names.items()
            if name in VEHICLE_CLASSES
        ]

    def detect_vehicles(self, frame_bgr) -> List[Dict]:
        h, w = frame_bgr.shape[:2]
        min_area = int(self.min_box_area_ratio * (w * h))

        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)

        results = self.model.predict(
            source=frame_rgb,
            conf=self.conf,
            iou=self.iou,
            imgsz=self.imgsz,
            classes=self.vehicle_class_ids,   # ✅ exclut person dès l’inférence
            verbose=False,
        )

        detections: List[Dict] = []
        for r in results:
            for box in r.boxes:
                cls_id = int(box.cls[0])
                score = float(box.conf[0])
                label = r.names[cls_id]

                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                area = max(0, x2 - x1) * max(0, y2 - y1)
                if area < min_area:
                    continue

                detections.append({
                    "type": label,
                    "confidence": score,
                    "bbox": (x1, y1, x2, y2),
                })

        return detections
