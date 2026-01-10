# backend/analysis/metrics_builder.py
from datetime import datetime
from typing import List, Tuple, Optional

from ..models import TrafficMetric, VehicleDetection


def compute_congestion_level(
    vehicle_count: int,
    occupancy_ratio: float = 0.0,
    *,
    max_count: float = 30.0,
    max_occ: float = 0.22,
    w_count: float = 0.55,
    w_occ: float = 0.45,
) -> Tuple[str, float]:
    """
    congestion = combinaison count + densité (occupation bbox).
    occupancy_ratio: 0..1
    max_count/max_occ permettent d'ajuster par caméra/route plus tard.
    """
    count_score = min(vehicle_count / max_count, 1.0) if max_count > 0 else 0.0
    occ_score = min(occupancy_ratio / max_occ, 1.0) if max_occ > 0 else 0.0

    score = w_count * count_score + w_occ * occ_score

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
    vehicle_count_for_congestion: Optional[int] = None,
    congestion_level_override: Optional[str] = None,
    congestion_score_override: Optional[float] = None,
    *,
    store_detections: bool = True,
    max_detections_to_store: int = 50,
) -> Tuple[TrafficMetric, List[VehicleDetection]]:
    """
    store_detections: permet de ne pas stocker les bbox en DB (pour limiter la taille)
    max_detections_to_store: coupe les bbox si trop nombreuses
    """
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
    if store_detections and detections:
        # tri par confiance, puis coupe
        detections_sorted = sorted(detections, key=lambda d: float(d.get("confidence", 0.0)), reverse=True)
        for det in detections_sorted[:max_detections_to_store]:
            x1, y1, x2, y2 = det["bbox"]
            vd_list.append(
                VehicleDetection(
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
            )

    return metric, vd_list
