import argparse
import logging
import time
from datetime import datetime, timedelta
from typing import Iterable, List, Tuple

from backend.analysis.metrics_builder import compute_congestion_level
from backend.config import settings
from backend.database import SessionLocal, init_db
from backend.logging_config import configure_logging
from backend import models
from backend.utils.clock import utcnow

logger = logging.getLogger("prediction_worker")


def purge_old_detections(db) -> int:
    """TimescaleDB retention only drops traffic_metrics chunks; detections are purged here."""
    days = settings.METRICS_RETENTION_DAYS
    if days <= 0:
        return 0
    cutoff = utcnow() - timedelta(days=days)
    deleted = (
        db.query(models.VehicleDetection)
        .filter(models.VehicleDetection.metric_timestamp < cutoff)
        .delete(synchronize_session=False)
    )
    db.commit()
    return deleted


def parse_horizons(raw: str) -> List[int]:
    parts = [p.strip() for p in (raw or "").split(",") if p.strip()]
    horizons = []
    for part in parts:
        try:
            val = int(part)
        except ValueError:
            continue
        if val > 0:
            horizons.append(val)
    horizons = sorted(set(horizons))
    if not horizons:
        raise ValueError("No valid horizons provided.")
    return horizons


def level_from_score(score: float) -> str:
    if score < 0.25:
        return "low"
    if score < 0.50:
        return "medium"
    if score < 0.75:
        return "high"
    return "critical"


def linear_forecast(points: List[Tuple[float, float]], target_x: float) -> float:
    if not points:
        return 0.0
    if len(points) == 1:
        return float(points[0][1])

    n = float(len(points))
    x_mean = sum(x for x, _ in points) / n
    y_mean = sum(y for _, y in points) / n
    denom = sum((x - x_mean) ** 2 for x, _ in points)
    if denom <= 1e-9:
        return float(points[-1][1])
    slope = sum((x - x_mean) * (y - y_mean) for x, y in points) / denom
    return y_mean + slope * (target_x - x_mean)


def load_route_ids(db, cutoff: datetime) -> List[str]:
    rows = (
        db.query(models.TrafficMetric.route_id)
        .filter(models.TrafficMetric.timestamp >= cutoff)
        .distinct()
        .all()
    )
    return [row[0] for row in rows if row and row[0]]


def build_predictions_for_route(
    db,
    route_id: str,
    now: datetime,
    window_minutes: int,
    min_samples: int,
    horizons: Iterable[int],
    model_name: str,
) -> List[models.TrafficPrediction]:
    cutoff = now - timedelta(minutes=window_minutes)
    metrics = (
        db.query(models.TrafficMetric)
        .filter(models.TrafficMetric.route_id == route_id)
        .filter(models.TrafficMetric.timestamp >= cutoff)
        .order_by(models.TrafficMetric.timestamp.asc())
        .all()
    )
    if len(metrics) < min_samples:
        return []

    first_ts = metrics[0].timestamp
    if not first_ts:
        return []

    count_points: List[Tuple[float, float]] = []
    score_points: List[Tuple[float, float]] = []
    for metric in metrics:
        if not metric.timestamp:
            continue
        x = (metric.timestamp - first_ts).total_seconds()
        count_points.append((x, float(metric.vehicle_count or 0)))
        if metric.congestion_score is not None:
            score_points.append((x, float(metric.congestion_score)))

    predictions: List[models.TrafficPrediction] = []
    for horizon in horizons:
        target_time = now + timedelta(minutes=horizon)
        target_x = (target_time - first_ts).total_seconds()

        pred_count = linear_forecast(count_points, target_x) if count_points else 0.0
        pred_count = max(0.0, pred_count)
        pred_count_int = int(round(pred_count))

        pred_score = None
        if len(score_points) >= 2:
            pred_score = linear_forecast(score_points, target_x)
        elif len(score_points) == 1:
            pred_score = score_points[0][1]

        if pred_score is not None:
            pred_score = min(max(float(pred_score), 0.0), 1.0)
            level = level_from_score(pred_score)
        else:
            level, _ = compute_congestion_level(pred_count_int, 0.0)

        predictions.append(
            models.TrafficPrediction(
                route_id=route_id,
                prediction_time=now,
                target_timestamp=target_time,
                horizon_minutes=int(horizon),
                predicted_vehicle_count=pred_count_int,
                predicted_congestion_level=level,
                model_name=model_name,
            )
        )

    return predictions


def run_once(
    window_minutes: int,
    min_samples: int,
    horizons: Iterable[int],
    model_name: str,
    replace_future: bool,
) -> int:
    now = utcnow()
    cutoff = now - timedelta(minutes=window_minutes)

    db = SessionLocal()
    try:
        route_ids = load_route_ids(db, cutoff)
        total = 0
        for route_id in route_ids:
            preds = build_predictions_for_route(
                db,
                route_id,
                now,
                window_minutes,
                min_samples,
                horizons,
                model_name,
            )
            if not preds:
                continue

            if replace_future:
                horizon_list = [p.horizon_minutes for p in preds]
                (
                    db.query(models.TrafficPrediction)
                    .filter(models.TrafficPrediction.route_id == route_id)
                    .filter(models.TrafficPrediction.horizon_minutes.in_(horizon_list))
                    .filter(models.TrafficPrediction.target_timestamp >= now)
                    .delete(synchronize_session=False)
                )

            db.add_all(preds)
            total += len(preds)

        db.commit()
        purged = purge_old_detections(db)
        if purged:
            logger.info("Purged %s vehicle detections older than %s days", purged, settings.METRICS_RETENTION_DAYS)
        return total
    finally:
        db.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate traffic predictions from metrics.")
    parser.add_argument("--window-minutes", type=int, default=30)
    parser.add_argument("--min-samples", type=int, default=10)
    parser.add_argument("--horizons", type=str, default="5,10,15")
    parser.add_argument("--interval-sec", type=int, default=300)
    parser.add_argument("--model-name", type=str, default="baseline-linear")
    parser.add_argument("--once", action="store_true", help="Run once and exit.")
    parser.add_argument(
        "--keep-future",
        action="store_true",
        help="Do not delete future predictions before inserting new ones.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    configure_logging()
    horizons = parse_horizons(args.horizons)
    init_db()

    if args.once:
        total = run_once(
            window_minutes=args.window_minutes,
            min_samples=args.min_samples,
            horizons=horizons,
            model_name=args.model_name,
            replace_future=not args.keep_future,
        )
        logger.info("Inserted %s predictions", total)
        return

    while True:
        start = time.time()
        try:
            total = run_once(
                window_minutes=args.window_minutes,
                min_samples=args.min_samples,
                horizons=horizons,
                model_name=args.model_name,
                replace_future=not args.keep_future,
            )
            logger.info("Inserted %s predictions", total)
        except Exception as exc:
            logger.exception("Prediction worker error: %s", exc)
        elapsed = time.time() - start
        time.sleep(max(1.0, args.interval_sec - elapsed))


if __name__ == "__main__":
    main()
