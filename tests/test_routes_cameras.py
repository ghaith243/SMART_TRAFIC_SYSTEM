import json
from datetime import timedelta

import pytest
from sqlalchemy import text

from backend import models
from backend.services.redis_camera_service import redis_client
from backend.utils.clock import utcnow


def _camera(code, route_id="FIX_R1", **extra):
    base = {
        "camera_code": code,
        "name": f"Camera {code}",
        "route_id": route_id,
        "source_type": "local",
        "source_url": "cam1_day.mp4",
        "is_active": True,
        "location_lat": 36.80,
        "location_lon": 10.18,
    }
    base.update(extra)
    return base


@pytest.mark.parametrize(
    "payload",
    [
        {"id": "R/1", "name": "slash breaks /routes/{id}"},
        {"id": "", "name": "empty id"},
        {"id": "x" * 65, "name": "too long id"},
        {"id": "OK1", "name": ""},
        {"id": "OK1", "name": "n" * 201},
        {"id": "OK1", "name": "ok", "lanes": -1},
        {"id": "OK1", "name": "ok", "length_km": -5},
        {"id": "OK1", "name": "ok", "priority": 1000},
        {"id": "OK1", "name": "ok", "description": "d" * 2001},
    ],
)
def test_route_payload_validation(client, admin_headers, payload):
    response = client.post("/routes/", json=payload, headers=admin_headers)
    assert response.status_code == 422, response.text
    assert isinstance(response.json()["detail"], list)


@pytest.mark.parametrize(
    "overrides",
    [
        {"source_type": "ftp"},
        {"location_lat": 100},
        {"location_lon": -200},
        {"camera_code": "bad/code"},
        {"source_url": ""},
        {"name": "n" * 201},
    ],
)
def test_camera_payload_validation(client, admin_headers, route, overrides):
    response = client.post("/cameras/", json=_camera("VAL_CAM", **overrides), headers=admin_headers)
    assert response.status_code == 422, response.text


def test_camera_business_rules(client, admin_headers, route):
    assert client.post("/cameras/", json=_camera("RULE_CAM", route_id="NO_SUCH_ROUTE"), headers=admin_headers).status_code == 400
    assert client.post("/cameras/", json=_camera("RULE_CAM"), headers=admin_headers).status_code == 201
    assert client.post("/cameras/", json=_camera("RULE_CAM"), headers=admin_headers).status_code == 400
    assert client.put("/cameras/RULE_CAM", json={"route_id": "NO_SUCH_ROUTE"}, headers=admin_headers).status_code == 400
    assert client.put("/cameras/RULE_CAM", json={}, headers=admin_headers).status_code == 200
    assert client.get("/cameras/NOPE").status_code == 404
    assert client.delete("/cameras/RULE_CAM", headers=admin_headers).status_code == 204
    assert client.delete("/cameras/RULE_CAM", headers=admin_headers).status_code == 404


def test_route_listing_tolerates_rows_without_created_at(client, db):
    db.execute(text("INSERT INTO routes (id, name, priority) VALUES ('IMPORTED_R', 'imported by SQL', 1)"))
    db.commit()
    response = client.get("/routes/")
    assert response.status_code == 200, response.text
    imported = next(r for r in response.json() if r["id"] == "IMPORTED_R")
    assert imported["created_at"] is None
    db.execute(text("DELETE FROM routes WHERE id = 'IMPORTED_R'"))
    db.commit()


def test_camera_listing_merges_live_metrics_from_redis(client, admin_headers, route):
    client.post("/cameras/", json=_camera("LIVE_CAM"), headers=admin_headers)
    redis_client.setex(
        "camera:frame:LIVE_CAM",
        60,
        json.dumps({
            "camera_code": "LIVE_CAM", "route_id": "FIX_R1", "video_filename": "cam1_day.mp4",
            "timestamp": utcnow().isoformat(), "vehicle_count": 17, "avg_speed_kmh": 0,
            "congestion_level": "high",
        }),
    )
    listed = next(c for c in client.get("/cameras/").json() if c["camera_code"] == "LIVE_CAM")
    assert (listed["vehicle_count"], listed["congestion_level"]) == (17, "high")
    single = client.get("/cameras/LIVE_CAM").json()
    assert (single["vehicle_count"], single["congestion_level"]) == (17, "high")
    assert client.get("/cameras/LIVE_CAM/latest-frame").json()["vehicle_count"] == 17

    redis_client.delete("camera:frame:LIVE_CAM")
    assert client.get("/cameras/LIVE_CAM").json()["congestion_level"] == "N/A"
    assert client.get("/cameras/LIVE_CAM/latest-frame").status_code == 404
    client.delete("/cameras/LIVE_CAM", headers=admin_headers)


def test_start_stop_live_toggle_is_active_even_without_rabbitmq(client, admin_headers, route):
    client.post("/cameras/", json=_camera("TOGGLE_CAM"), headers=admin_headers)
    assert client.post("/cameras/TOGGLE_CAM/stop-live", headers=admin_headers).status_code == 202
    assert client.get("/cameras/TOGGLE_CAM").json()["is_active"] is False
    assert client.post("/cameras/TOGGLE_CAM/start-live", headers=admin_headers).status_code == 202
    assert client.get("/cameras/TOGGLE_CAM").json()["is_active"] is True
    assert client.post("/cameras/NOPE/start-live", headers=admin_headers).status_code == 404
    client.delete("/cameras/TOGGLE_CAM", headers=admin_headers)


def _seed_history(db, route_id, camera_id):
    now = utcnow()
    for i in range(3):
        db.add(models.TrafficMetric(
            route_id=route_id, timestamp=now - timedelta(seconds=i), camera_id=camera_id, vehicle_count=20,
            congestion_level="high", congestion_score=0.6, processing_time=0.1,
        ))
    db.flush()
    db.add(models.VehicleDetection(route_id=route_id, metric_timestamp=now, vehicle_type="car", confidence=0.9))
    db.add(models.TrafficPrediction(
        route_id=route_id, prediction_time=now, target_timestamp=now + timedelta(minutes=5), horizon_minutes=5,
        predicted_vehicle_count=10, predicted_congestion_level="low", model_name="t",
    ))
    db.add(models.TrafficIncident(
        route_id=route_id, incident_type="jam", severity="high", message="m", detected_at=now,
    ))
    db.commit()


def test_worker_style_metric_and_detection_insert_works_on_the_hypertable(db, route):
    """Regression: a FK from vehicle_detections to the hypertable made every worker insert fail."""
    from backend.analysis.metrics_builder import build_metric_and_detections

    metric, detections = build_metric_and_detections(
        route_id="FIX_R1", camera_id=None, timestamp=utcnow(),
        detections=[{"type": "car", "confidence": 0.9, "bbox": (1, 2, 30, 40)}],
        processing_time=0.1, store_detections=True,
    )
    db.add(metric)
    db.add_all(detections)
    db.commit()
    assert db.query(models.VehicleDetection).filter_by(route_id="FIX_R1").count() >= 1
    db.query(models.VehicleDetection).filter_by(route_id="FIX_R1").delete()
    db.query(models.TrafficMetric).filter_by(route_id="FIX_R1").delete()
    db.commit()


def test_delete_camera_removes_its_history(client, admin_headers, db, route):
    cam = client.post("/cameras/", json=_camera("DEL_CAM"), headers=admin_headers).json()
    _seed_history(db, "FIX_R1", cam["id"])

    assert client.delete("/cameras/DEL_CAM", headers=admin_headers).status_code == 204
    assert db.query(models.TrafficMetric).filter_by(camera_id=cam["id"]).count() == 0
    assert db.query(models.VehicleDetection).filter_by(route_id="FIX_R1").count() == 0
    # Route-level rows are not the camera's: they must survive.
    assert db.query(models.TrafficPrediction).filter_by(route_id="FIX_R1").count() == 1
    db.query(models.TrafficPrediction).filter_by(route_id="FIX_R1").delete()
    db.query(models.TrafficIncident).filter_by(route_id="FIX_R1").delete()
    db.commit()


def test_delete_route_cascades_to_everything_that_references_it(client, admin_headers, db):
    assert client.post("/routes/", json={"id": "CASCADE_R", "name": "cascade"}, headers=admin_headers).status_code == 201
    cam = client.post("/cameras/", json=_camera("CASCADE_CAM", route_id="CASCADE_R"), headers=admin_headers).json()
    _seed_history(db, "CASCADE_R", cam["id"])
    n1 = models.RoadNode(code="CASC_A", latitude=36.8, longitude=10.1)
    n2 = models.RoadNode(code="CASC_B", latitude=36.81, longitude=10.11)
    db.add_all([n1, n2])
    db.flush()
    db.add(models.RoadEdge(from_node_id=n1.id, to_node_id=n2.id, route_id="CASCADE_R", length_m=100))
    db.commit()

    assert client.delete("/routes/CASCADE_R", headers=admin_headers).status_code == 204
    assert client.get("/routes/CASCADE_R").status_code == 404
    assert db.query(models.Camera).filter_by(route_id="CASCADE_R").count() == 0
    assert db.query(models.TrafficMetric).filter_by(route_id="CASCADE_R").count() == 0
    assert db.query(models.VehicleDetection).filter_by(route_id="CASCADE_R").count() == 0
    assert db.query(models.TrafficPrediction).filter_by(route_id="CASCADE_R").count() == 0
    assert db.query(models.TrafficIncident).filter_by(route_id="CASCADE_R").count() == 0
    assert db.query(models.RoadEdge).filter_by(route_id="CASCADE_R").count() == 0
    # Nodes are shared between routes and must be kept.
    assert db.query(models.RoadNode).filter(models.RoadNode.code.in_(["CASC_A", "CASC_B"])).count() == 2
    db.query(models.RoadNode).filter(models.RoadNode.code.in_(["CASC_A", "CASC_B"])).delete(synchronize_session=False)
    db.commit()
    assert client.delete("/routes/CASCADE_R", headers=admin_headers).status_code == 404


def test_route_update_only_touches_sent_fields(client, admin_headers, route):
    assert client.put("/routes/FIX_R1", json={"lanes": 0, "length_km": 0}, headers=admin_headers).json()["lanes"] == 0
    updated = client.put("/routes/FIX_R1", json={"description": "d"}, headers=admin_headers).json()
    assert updated["lanes"] == 0 and updated["length_km"] == 0 and updated["description"] == "d"
    assert client.put("/routes/NOPE", json={"lanes": 1}, headers=admin_headers).status_code == 404
