from datetime import timedelta
from pathlib import Path

import pytest

from backend import models
from backend.analysis.metrics_builder import build_metric_and_detections, compute_congestion_level
from backend.config.settings import STATIC_DIR, VIDEO_BASE_PATH, normalize_database_url
from backend.utils.security import hash_password, needs_rehash, verify_password
from backend.utils.text import normalize_text
from backend.workers import prediction_worker
from backend.utils.clock import utcnow


@pytest.mark.parametrize(
    "count,occupancy,expected",
    [(0, 0.0, "low"), (5, 0.05, "low"), (15, 0.1, "medium"), (30, 0.22, "critical"), (40, 0.0, "high"), (0, 0.22, "medium")],
)
def test_congestion_levels(count, occupancy, expected):
    level, score = compute_congestion_level(count, occupancy)
    assert level == expected and 0.0 <= score <= 1.0


def test_metric_builder_stores_the_best_detections_only():
    dets = [{"type": "car", "confidence": c / 10, "bbox": (0, 0, 10, 10)} for c in range(1, 6)]
    metric, stored = build_metric_and_detections("R", 1, utcnow(), dets, 0.1, max_detections_to_store=2)
    assert metric.vehicle_count == 5
    assert [d.confidence for d in stored] == [0.5, 0.4]
    _, none = build_metric_and_detections("R", 1, utcnow(), dets, 0.1, store_detections=False)
    assert none == []


def test_password_hashing_formats():
    hashed = hash_password("pw")
    assert hashed.startswith("pbkdf2_sha256$600000$")
    assert verify_password("pw", hashed) and not verify_password("PW", hashed)
    assert not needs_rehash(hashed)
    assert not verify_password("pw", None) and not verify_password("pw", "garbage")
    assert hash_password("pw") != hashed  # fresh salt every time


def test_normalize_text():
    assert normalize_text("  Rue Khaznâdar, N°3 !") == "rue khaznadar n3"
    assert normalize_text("") == ""


def test_database_url_forces_psycopg2_driver():
    assert normalize_database_url("postgresql://u:p@h/db") == "postgresql+psycopg2://u:p@h/db"
    assert normalize_database_url("postgresql+psycopg2://u:p@h/db") == "postgresql+psycopg2://u:p@h/db"
    assert normalize_database_url("sqlite:///x.db") == "sqlite:///x.db"


def test_worker_source_resolution():
    from backend.workers.sources import resolve_source

    base = Path(VIDEO_BASE_PATH).resolve()
    assert resolve_source("rtsp", "rtsp://cam/stream") == "rtsp://cam/stream"
    assert resolve_source("http", "http://cam/stream.m3u8") == "http://cam/stream.m3u8"
    assert resolve_source("local", "cam1.mp4") == str(base / "cam1.mp4")
    assert resolve_source("local", "sub/cam1.mp4") == str(base / "sub/cam1.mp4")
    assert resolve_source("local", "static/videos/cam1.mp4") == str(Path(STATIC_DIR).resolve() / "videos/cam1.mp4")
    # Anything outside the videos folder is refused: the worker can never be pointed at host files.
    assert resolve_source("local", "/etc/passwd") == ""
    assert resolve_source("local", "../../etc/passwd") == ""
    assert resolve_source("local", str(base / ".." / "secret.mp4")) == ""
    assert resolve_source("local", "") == ""


def test_prediction_helpers():
    assert prediction_worker.parse_horizons("15, 5,x,5,-1") == [5, 15]
    with pytest.raises(ValueError):
        prediction_worker.parse_horizons("")
    assert prediction_worker.linear_forecast([(0, 10), (60, 20)], 120) == pytest.approx(30)
    assert prediction_worker.linear_forecast([(0, 7)], 999) == 7
    assert prediction_worker.linear_forecast([], 999) == 0.0
    assert prediction_worker.level_from_score(0.74) == "high" and prediction_worker.level_from_score(0.75) == "critical"


def test_prediction_worker_run_once_replaces_future_predictions(db, route):
    now = utcnow()
    for i in range(12):
        db.add(models.TrafficMetric(
            route_id="FIX_R1", timestamp=now - timedelta(minutes=i), vehicle_count=10 + i, congestion_level="low",
            congestion_score=0.1 + 0.02 * i, processing_time=0.1,
        ))
    db.commit()

    assert prediction_worker.run_once(30, 10, [5, 10], "t", replace_future=True) == 2
    assert prediction_worker.run_once(30, 10, [5, 10], "t", replace_future=True) == 2
    assert db.query(models.TrafficPrediction).filter_by(route_id="FIX_R1").count() == 2
    assert prediction_worker.run_once(30, 10, [5], "t", replace_future=False) == 1
    assert db.query(models.TrafficPrediction).filter_by(route_id="FIX_R1").count() == 3
    assert prediction_worker.run_once(30, 100, [5], "t", replace_future=True) == 0  # not enough samples

    db.query(models.TrafficPrediction).filter_by(route_id="FIX_R1").delete()
    db.query(models.TrafficMetric).filter_by(route_id="FIX_R1").delete()
    db.commit()
