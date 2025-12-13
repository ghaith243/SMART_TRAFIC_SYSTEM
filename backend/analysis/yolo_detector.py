# backend/analysis/yolo_detector.py
from typing import List, Tuple
import cv2
from ultralytics import YOLO

# Types de véhicules à garder
VEHICLE_CLASSES = {
    "car",
    "truck",
    "bus",
    "motorcycle",
    "bicycle",
    "train"
}

class YoloVehicleDetector:
    def __init__(self, model_path: str = "yolov8n.pt"):
        """
        Initialise le modèle YOLO.
        - model_path: chemin vers le poids YOLO (yolov8n.pt, yolov8s.pt, etc.)
        """
        self.model = YOLO(model_path)

    def detect_vehicles(self, frame_bgr) -> List[dict]:
        """
        Détecte les véhicules dans une frame OpenCV (BGR).
        Retourne une liste de dicts : 
        {
          "type": "car",
          "confidence": 0.87,
          "bbox": (x1, y1, x2, y2)
        }
        """
        # YOLO attend du RGB, on convertit
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)

        results = self.model(frame_rgb, verbose=False)

        detections = []
        for result in results:
            for box in result.boxes:
                cls_id = int(box.cls[0])
                score = float(box.conf[0])
                label = result.names[cls_id]

                if label not in VEHICLE_CLASSES:
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                detections.append(
                    {
                        "type": label,
                        "confidence": score,
                        "bbox": (x1, y1, x2, y2),
                    }
                )
        return detections
