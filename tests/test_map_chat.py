import json
from datetime import timedelta

import pytest

from backend import models
from backend.services import graph_cache
from backend.services.redis_camera_service import redis_client
from backend.utils.clock import utcnow


@pytest.fixture(scope="module")
def square_graph(client, admin_headers):
    """A -> B -> D on route G1 (200 m) versus A -> C -> D on route G2 (300 m); C -> D is one-way."""
    from backend.database import SessionLocal

    for rid in ("G1", "G2"):
        client.post("/routes/", json={"id": rid, "name": f"Graph route {rid}"}, headers=admin_headers)

    db = SessionLocal()
    try:
        a = models.RoadNode(code="SQ_A", name="Place Alpha", latitude=36.8000, longitude=10.1800)
        b = models.RoadNode(code="SQ_B", name="Place Bravo", latitude=36.8009, longitude=10.1800)
        c = models.RoadNode(code="SQ_C", name="Place Charlie", latitude=36.8000, longitude=10.1812)
        d = models.RoadNode(code="SQ_D", name="Place Delta", latitude=36.8009, longitude=10.1812)
        db.add_all([a, b, c, d])
        db.flush()
        db.add_all([
            models.RoadEdge(from_node_id=a.id, to_node_id=b.id, route_id="G1", length_m=100, is_bidirectional=True),
            models.RoadEdge(from_node_id=b.id, to_node_id=d.id, route_id="G1", length_m=100, is_bidirectional=True),
            models.RoadEdge(from_node_id=a.id, to_node_id=c.id, route_id="G2", length_m=150, is_bidirectional=True),
            models.RoadEdge(from_node_id=c.id, to_node_id=d.id, route_id="G2", length_m=150, is_bidirectional=False),
            models.RoadEdge(from_node_id=a.id, to_node_id=d.id, route_id="G2", length_m=0, is_bidirectional=True),  # ignored
        ])
        db.commit()
        ids = {"A": a.id, "B": b.id, "C": c.id, "D": d.id}
    finally:
        db.close()
    graph_cache.invalidate()
    yield ids

    db = SessionLocal()
    try:
        db.query(models.TrafficMetric).filter(models.TrafficMetric.route_id.in_(["G1", "G2"])).delete(synchronize_session=False)
        db.query(models.TrafficPrediction).filter(models.TrafficPrediction.route_id.in_(["G1", "G2"])).delete(synchronize_session=False)
        db.query(models.RoadEdge).filter(models.RoadEdge.from_node_id.in_(ids.values())).delete(synchronize_session=False)
        db.query(models.RoadNode).filter(models.RoadNode.id.in_(ids.values())).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()
    for rid in ("G1", "G2"):
        client.delete(f"/routes/{rid}", headers=admin_headers)
    graph_cache.invalidate()


def _path(client, start, end, use_congestion):
    response = client.post("/map/path", json={"start_node_id": start, "end_node_id": end, "use_congestion": use_congestion})
    assert response.status_code == 200, response.text
    return response.json()


def _congest(db, route_id, score, age=timedelta(0)):
    db.add(models.TrafficMetric(
        route_id=route_id, timestamp=utcnow() - age, vehicle_count=25, congestion_level="critical",
        congestion_score=score, processing_time=0.1,
    ))
    db.commit()


def test_shortest_path_and_direction(client, square_graph):
    ids = square_graph
    result = _path(client, ids["A"], ids["D"], use_congestion=False)
    assert [p["node_id"] for p in result["path"]] == [ids["A"], ids["B"], ids["D"]]
    assert result["total_length_m"] == 200 and result["total_cost"] == 200

    # C -> D is one-way, so D -> C must go around through B and A.
    back = _path(client, ids["D"], ids["C"], use_congestion=False)
    assert [p["node_id"] for p in back["path"]] == [ids["D"], ids["B"], ids["A"], ids["C"]]

    assert client.post("/map/path", json={"start_node_id": ids["A"], "end_node_id": 999999}).status_code == 400


def test_recent_congestion_changes_the_route_but_stale_metrics_do_not(client, db, square_graph):
    ids = square_graph
    _congest(db, "G1", 0.9)
    congested = _path(client, ids["A"], ids["D"], use_congestion=True)
    assert [p["node_id"] for p in congested["path"]] == [ids["A"], ids["C"], ids["D"]]
    # The detour is longer (300 m) but cheaper than the congested 200 m route (200 m x factor 3.7 = 740).
    assert congested["total_length_m"] == 300 and congested["total_cost"] == 300
    assert _path(client, ids["A"], ids["D"], use_congestion=False)["total_length_m"] == 200

    db.query(models.TrafficMetric).filter_by(route_id="G1").delete()
    db.commit()
    _congest(db, "G1", 0.9, age=timedelta(hours=2))  # older than CONGESTION_WINDOW_MINUTES
    assert [p["node_id"] for p in _path(client, ids["A"], ids["D"], True)["path"]] == [ids["A"], ids["B"], ids["D"]]
    db.query(models.TrafficMetric).filter_by(route_id="G1").delete()
    db.commit()


def test_nearest_node(client, square_graph):
    ids = square_graph
    nearest = client.get("/map/nearest", params={"lat": 36.8000, "lon": 10.1799}).json()
    assert nearest["id"] == ids["A"]
    excluded = client.get("/map/nearest", params={"lat": 36.8000, "lon": 10.1799, "exclude_id": ids["A"]}).json()
    assert excluded["id"] != ids["A"]
    assert client.get("/map/nearest", params={"lat": 0.0, "lon": 0.0}).status_code == 404
    assert client.get("/map/nearest", params={"lat": "abc", "lon": 1}).status_code == 422


def test_edges_listing_includes_coordinates(client, square_graph):
    edges = client.get("/map/edges").json()
    mine = [e for e in edges if e["from_node_id"] == square_graph["A"]]
    assert mine and all(e["from_lat"] == 36.8 for e in mine)


def test_graph_cache_serves_from_memory_and_reloads_for_unknown_nodes(db, square_graph, monkeypatch):
    monkeypatch.setattr(graph_cache, "GRAPH_CACHE_TTL_SEC", 60.0)
    graph_cache.invalidate()
    first = graph_cache.get_graph(db)
    assert square_graph["A"] in first.nodes
    assert graph_cache.get_graph(db) is first  # cache hit, no reload

    extra = models.RoadNode(code="SQ_LATE", latitude=36.79, longitude=10.17)
    db.add(extra)
    db.commit()
    assert extra.id not in graph_cache.get_graph(db).nodes  # still the cached copy
    first.loaded_at -= 5  # pretend the copy is a few seconds old
    reloaded = graph_cache.get_graph(db, required_nodes=(extra.id,))
    assert reloaded is not first and extra.id in reloaded.nodes

    db.delete(extra)
    db.commit()
    graph_cache.invalidate()


def test_adjacency_ignores_non_positive_lengths_and_respects_direction():
    adjacency = graph_cache.build_adjacency([(1, 2, 10.0, "r", True), (2, 3, 5.0, "r", False), (1, 3, 0.0, "r", True)])
    assert adjacency == {1: [(2, 10.0, "r")], 2: [(1, 10.0, "r"), (3, 5.0, "r")]}


def test_a_star_handles_stale_heap_entries():
    from backend.api.map import _a_star_path
    from backend.services.graph_cache import NodeRec

    nodes = {i: NodeRec(i, str(i), None, None, None) for i in range(1, 6)}
    # 1->2 (10), 2->5 (100), 1->3 (1), 3->2 (1): node 2 is reached first at cost 10, then again at cost 2.
    adjacency = graph_cache.build_adjacency([
        (1, 2, 10.0, "", False), (2, 5, 100.0, "", False), (1, 3, 1.0, "", False), (3, 2, 1.0, "", False),
    ])
    path, length, cost, _ = _a_star_path(adjacency, nodes, 1, 5, {})
    assert path == [1, 3, 2, 5] and length == 102 and cost == 102


# ---------------------------------------------------------------- chatbot


def test_chat_input_validation_and_clarification(client):
    assert client.post("/chat/ask", json={"message": "x" * 501}).status_code == 422
    assert client.post("/chat/ask", json={"message": "hi", "user_lat": 95}).status_code == 422
    assert client.post("/chat/ask", json={"message": "   "}).json()["intent"] == "clarify"
    body = client.post("/chat/ask", json={"message": "bonjour"}).json()
    assert body["intent"] == "clarify" and body["suggestions"]


def test_chat_route_status_uses_latest_metric_then_prediction(client, db, square_graph):
    _congest(db, "G1", 0.8)
    body = client.post("/chat/ask", json={"message": "trafic sur la route G1 maintenant"}).json()
    assert body["intent"] == "traffic_status"
    assert body["route_ids"] == ["G1"] and body["congestion_level"] == "critical" and body["is_congested"] is True

    now = utcnow()
    db.add(models.TrafficPrediction(
        route_id="G1", prediction_time=now, target_timestamp=now + timedelta(minutes=15), horizon_minutes=15,
        predicted_vehicle_count=2, predicted_congestion_level="low", model_name="t",
    ))
    db.commit()
    body = client.post("/chat/ask", json={"message": "trafic sur la route G1 dans 15 min"}).json()
    assert body["horizon_minutes"] == 15 and body["congestion_level"] == "low" and "dans 15 min" in body["reply"]

    # A stale prediction (older than 30 min) is ignored: fall back to the live metric.
    db.query(models.TrafficPrediction).filter_by(route_id="G1").update({"prediction_time": now - timedelta(hours=1)})
    db.commit()
    body = client.post("/chat/ask", json={"message": "trafic sur la route G1 dans 15 min"}).json()
    assert body["congestion_level"] == "critical"

    db.query(models.TrafficPrediction).filter_by(route_id="G1").delete()
    db.query(models.TrafficMetric).filter_by(route_id="G1").delete()
    db.commit()


def test_chat_trip_between_named_places(client, square_graph):
    body = client.post("/chat/ask", json={"message": "de Place Alpha a Place Delta, est-ce qu'il y a un bouchon ?"}).json()
    assert body["intent"] == "trip_check", body
    assert body["origin"] == "Place Alpha" and body["destination"] == "Place Delta"
    assert [p["node_id"] for p in body["path"]] == [square_graph["A"], square_graph["B"], square_graph["D"]]
    assert body["route_ids"] == ["G1"] and body["total_length_m"] == 200


def test_chat_trip_from_user_position(client, square_graph):
    body = client.post("/chat/ask", json={
        "message": "aller vers Place Delta", "user_lat": 36.8000, "user_lon": 10.1799,
    }).json()
    assert body["intent"] == "trip_check" and body["origin"] == "Place Alpha", body

    missing = client.post("/chat/ask", json={"message": "aller vers Place Delta"}).json()
    assert missing["intent"] == "clarify" and "depart" in missing["reply"]


def test_chat_trip_between_adjacent_routes(client, square_graph):
    # G1 and G2 share nodes A and D; the trip must still be built from two distinct points.
    body = client.post("/chat/ask", json={"message": "trajet de Graph route G1 vers Graph route G2"}).json()
    assert body["intent"] == "trip_check" and body["origin"] == "Graph route G1", body
    assert body["destination"] == "Graph route G2" and len(body["path"]) >= 2 and body["total_length_m"] > 0


def test_chat_camera_status_prefers_live_frame(client, admin_headers, square_graph):
    client.post("/cameras/", json={
        "camera_code": "CHAT_CAM", "name": "Camera Khaznadar", "route_id": "G2", "source_type": "local",
        "source_url": "cam1_day.mp4", "is_active": True, "location_lat": 36.8, "location_lon": 10.18,
    }, headers=admin_headers)
    redis_client.setex("camera:frame:CHAT_CAM", 60, json.dumps({
        "camera_code": "CHAT_CAM", "route_id": "G2", "video_filename": "cam1_day.mp4",
        "timestamp": utcnow().isoformat(), "vehicle_count": 9, "avg_speed_kmh": 0, "congestion_level": "medium",
    }))
    body = client.post("/chat/ask", json={"message": "est-ce qu'il y a du trafic a la rue khaznadar ?"}).json()
    assert body["intent"] == "camera_status", body
    assert body["camera_code"] == "CHAT_CAM" and body["congestion_level"] == "medium" and body["camera_vehicle_count"] == 9
    redis_client.delete("camera:frame:CHAT_CAM")
    client.delete("/cameras/CHAT_CAM", headers=admin_headers)


def test_chat_does_not_match_a_camera_on_one_letter_fragments(client, admin_headers, square_graph):
    client.post("/cameras/", json={
        "camera_code": "DECOY_CAM", "name": "Stack cam", "route_id": "G1", "source_type": "local",
        "source_url": "cam1_day.mp4", "is_active": True,
    }, headers=admin_headers)
    try:
        body = client.post("/chat/ask", json={"message": "trafic sur la route R-QUI-N-EXISTE-PAS dans 15 min"}).json()
        assert body["intent"] == "clarify", body
        assert client.post("/chat/ask", json={"message": "trafic a la camera stack cam"}).json()["camera_code"] == "DECOY_CAM"
    finally:
        client.delete("/cameras/DECOY_CAM", headers=admin_headers)
