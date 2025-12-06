# backend/analysis/metrics_builder.py
from datetime import datetime
from typing import List, Tuple

from ..models import TrafficMetric, VehicleDetection


def compute_congestion_level(vehicle_count: int) -> Tuple[str, float]:
    """
    transforme un count brut en niveau de congestion + score.
    À ajuster selon ta logique métier.
    """
    if vehicle_count < 20:
        return "low", 0.2
    elif vehicle_count < 60:
        return "medium", 0.5
    elif vehicle_count < 120:
        return "high", 0.8
    else:
        return "critical", 1.0


def build_metric_and_detections(
    route_id: str,
    camera_id: int,
    timestamp: datetime,
    detections: List[dict],
    processing_time: float,
) -> Tuple[TrafficMetric, List[VehicleDetection]]:
    """
    À partir des detections YOLO, construit :
      - un objet TrafficMetric (SQLAlchemy, NON commit)
      - une liste de VehicleDetection (SQLAlchemy, NON commit)
    """
    vehicle_count = len(detections)
    congestion_level, congestion_score = compute_congestion_level(vehicle_count)

    metric = TrafficMetric(
        route_id=route_id,
        timestamp=timestamp,
        camera_id=camera_id,
        vehicle_count=vehicle_count,
        avg_speed=0.0,  # TODO plus tard : calcul via tracking / frame rate
        congestion_level=congestion_level,
        congestion_score=congestion_score,
        processing_time=processing_time,
        created_at=timestamp,
    )

    vd_list: List[VehicleDetection] = []
    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        vd = VehicleDetection(
            route_id=route_id,
            metric_timestamp=timestamp,
            vehicle_type=det["type"],
            confidence=det["confidence"],
            bbox_x1=x1,
            bbox_y1=y1,
            bbox_x2=x2,
            bbox_y2=y2,
            track_id=None,  # plus tard : ID de tracking
            created_at=timestamp,
        )
        vd_list.append(vd)

    return metric, vd_list
