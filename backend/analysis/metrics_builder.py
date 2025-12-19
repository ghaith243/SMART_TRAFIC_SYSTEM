# backend/analysis/metrics_builder.py
from datetime import datetime
from typing import List, Tuple

from ..models import TrafficMetric, VehicleDetection


def compute_congestion_level(vehicle_count: int, occupancy_ratio: float = 0.0) -> Tuple[str, float]:
    """
    congestion = combinaison count + densité (occupation bbox).
    occupancy_ratio: 0..1 (ex: 0.18 = 18% de l'image couverte par des véhicules)
    """
    # normalisations simples (à ajuster selon tes caméras)
    count_score = min(vehicle_count / 30.0, 1.0)          # 30 véhicules = score 1.0
    occ_score = min(occupancy_ratio / 0.22, 1.0)         # 22% d'occupation = score 1.0

    score = 0.55 * count_score + 0.45 * occ_score        # mélange

    if score < 0.25:
        return "low", score
    elif score < 0.50:
        return "medium", score
    elif score < 0.75:
        return "high", score
    else:
        return "critical", score


def build_metric_and_detections(
    route_id: str,
    camera_id: int,
    timestamp: datetime,
    detections: List[dict],
    processing_time: float,
    occupancy_ratio: float = 0.0,
    vehicle_count_for_congestion: int | None = None,
    congestion_level_override: str | None = None,
    congestion_score_override: float | None = None,
) -> Tuple[TrafficMetric, List[VehicleDetection]]:

    vehicle_count = len(detections)

    count_for_cong = vehicle_count_for_congestion if vehicle_count_for_congestion is not None else vehicle_count

    if congestion_level_override is not None and congestion_score_override is not None:
        congestion_level, congestion_score = congestion_level_override, congestion_score_override
    else:
        congestion_level, congestion_score = compute_congestion_level(count_for_cong, occupancy_ratio)

    metric = TrafficMetric(
        route_id=route_id,
        timestamp=timestamp,
        camera_id=camera_id,
        vehicle_count=vehicle_count,
        avg_speed=0.0,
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
            track_id=None,
            created_at=timestamp,
        )
        vd_list.append(vd)

    return metric, vd_list
