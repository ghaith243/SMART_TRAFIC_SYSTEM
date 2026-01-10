# backend/analysis/yolo_detector.py
from typing import List, Dict

import cv2
import torch
from ultralytics import YOLO

# Véhicules COCO (sans piétons). Ajoute "bicycle" si tu veux aussi les vélos.
VEHICLE_CLASSES = {"car", "truck", "bus", "motorcycle"}


class YoloVehicleDetector:
    def __init__(
        self,
        model_path: str = "yolov8s.pt",
        conf: float = 0.25,
        iou: float = 0.5,
        imgsz: int = 640,          # ✅ plus rapide
        min_box_area: int = 900,
        device: str = "auto",      # ✅ auto (cpu/gpu)
    ):
        self.model = YOLO(model_path)
        self.conf = float(conf)
        self.iou = float(iou)
        self.imgsz = int(imgsz)
        self.min_box_area = int(min_box_area)
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device

        # Récupération robuste des noms de classes (dict ou list)
        names = self.model.names
        if isinstance(names, dict):
            id_to_name = names
        else:
            # list -> dict
            id_to_name = {i: n for i, n in enumerate(names)}

        # IDs des classes véhicules (filtrage directement dans predict)
        self.vehicle_class_ids = [
            cls_id for cls_id, name in id_to_name.items()
            if name in VEHICLE_CLASSES
        ]

        if not self.vehicle_class_ids:
            raise RuntimeError(
                f"Aucune classe véhicule trouvée dans le modèle. "
                f"VEHICLE_CLASSES={VEHICLE_CLASSES}, model.names={id_to_name}"
            )

    def detect_vehicles(self, frame_bgr) -> List[Dict]:
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)

        results = self.model.predict(
            source=frame_rgb,
            conf=self.conf,
            iou=self.iou,
            imgsz=self.imgsz,
            classes=self.vehicle_class_ids,  # ✅ exclut person dès l’inférence
            device=self.device,
            verbose=False,
        )

        detections: List[Dict] = []
        for r in results:
            for box in r.boxes:
                cls_id = int(box.cls[0])
                score = float(box.conf[0])
                label = r.names[cls_id]

                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())

                # Filtre anti-faux positifs (bbox trop petite)
                if (x2 - x1) * (y2 - y1) < self.min_box_area:
                    continue

                detections.append(
                    {
                        "type": label,
                        "confidence": score,
                        "bbox": (x1, y1, x2, y2),
                    }
                )

        return detections
