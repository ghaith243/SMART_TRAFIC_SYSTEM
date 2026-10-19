from typing import List, Dict

import torch
from ultralytics import YOLO

VEHICLE_CLASSES = {"car", "truck", "bus", "motorcycle"}


class YoloVehicleDetector:
    def __init__(
        self,
        model_path: str = "yolov8s.pt",
        conf: float = 0.25,
        iou: float = 0.5,
        imgsz: int = 640,          
        min_box_area: int = 900,
        device: str = "auto",      
    ):
        self.model = YOLO(model_path)
        self.conf = float(conf)
        self.iou = float(iou)
        self.imgsz = int(imgsz)
        self.min_box_area = int(min_box_area)
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device

        names = self.model.names
        if isinstance(names, dict):
            id_to_name = names
        else:
            id_to_name = {i: n for i, n in enumerate(names)}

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
        # Ultralytics expects numpy frames in BGR order (OpenCV's native format).
        results = self.model.predict(
            source=frame_bgr,
            conf=self.conf,
            iou=self.iou,
            imgsz=self.imgsz,
            classes=self.vehicle_class_ids, 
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
