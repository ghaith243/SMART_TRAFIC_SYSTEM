import heapq
import math
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from ..database import get_db
from .. import models, schemas

router = APIRouter(prefix="/map", tags=["map"])


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    # Earth radius in meters
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius * c


def _latest_route_metrics(db: Session) -> Dict[str, Dict[str, Any]]:
    latest = (
        db.query(
            models.TrafficMetric.route_id.label("route_id"),
            func.max(models.TrafficMetric.timestamp).label("max_ts"),
        )
        .group_by(models.TrafficMetric.route_id)
        .subquery()
    )

    rows = (
        db.query(models.TrafficMetric)
        .join(
            latest,
            and_(
                models.TrafficMetric.route_id == latest.c.route_id,
                models.TrafficMetric.timestamp == latest.c.max_ts,
            ),
        )
        .all()
    )

    metrics: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        metrics[row.route_id] = {
            "score": float(row.congestion_score) if row.congestion_score is not None else None,
            "level": (row.congestion_level or "").lower(),
        }
    return metrics


def _route_congestion_factors(metrics: Dict[str, Dict[str, Any]]) -> Dict[str, float]:
    factors: Dict[str, float] = {}
    for route_id, data in metrics.items():
        score = data.get("score")
        if score is not None:
            factor = 1.0 + max(0.0, float(score))
        else:
            level = (data.get("level") or "").lower()
            factor = {"low": 1.0, "medium": 1.5, "high": 2.5}.get(level, 1.0)
        factors[route_id] = factor
    return factors


def _build_graph(edges: List[models.RoadEdge]) -> Dict[int, List[Tuple[int, float, Optional[str]]]]:
    graph: Dict[int, List[Tuple[int, float, Optional[str]]]] = {}
    for e in edges:
        if e.length_m is None or e.length_m <= 0:
            continue
        graph.setdefault(e.from_node_id, []).append((e.to_node_id, e.length_m, e.route_id))
        if e.is_bidirectional:
            graph.setdefault(e.to_node_id, []).append((e.from_node_id, e.length_m, e.route_id))
    return graph


def _build_path_points(path_nodes: List[int], nodes: Dict[int, models.RoadNode]) -> List[schemas.PathPoint]:
    path_points: List[schemas.PathPoint] = []
    for node_id in path_nodes:
        node = nodes.get(node_id)
        if node and node.latitude is not None and node.longitude is not None:
            path_points.append(
                schemas.PathPoint(
                    node_id=node_id,
                    latitude=node.latitude,
                    longitude=node.longitude,
                )
            )
    return path_points


def _a_star_path(
    graph: Dict[int, List[Tuple[int, float, Optional[str]]]],
    nodes: Dict[int, models.RoadNode],
    start: int,
    goal: int,
    factors: Dict[str, float],
    excluded_routes: Optional[Set[str]] = None,
) -> Tuple[List[int], float, float, List[Optional[str]]]:
    def heuristic(a_id: int, b_id: int) -> float:
        a = nodes.get(a_id)
        b = nodes.get(b_id)
        if not a or not b or a.latitude is None or a.longitude is None or b.latitude is None or b.longitude is None:
            return 0.0
        return _haversine_m(a.latitude, a.longitude, b.latitude, b.longitude)

    open_heap: List[Tuple[float, int]] = [(0.0, start)]
    came_from: Dict[int, Tuple[int, float, Optional[str]]] = {}
    cost_so_far: Dict[int, float] = {start: 0.0}

    while open_heap:
        _, current = heapq.heappop(open_heap)

        if current == goal:
            break

        for neighbor, length_m, route_id in graph.get(current, []):
            if excluded_routes and route_id in excluded_routes:
                continue
            factor = factors.get(route_id, 1.0)
            edge_cost = length_m * factor
            new_cost = cost_so_far[current] + edge_cost

            if neighbor not in cost_so_far or new_cost < cost_so_far[neighbor]:
                cost_so_far[neighbor] = new_cost
                priority = new_cost + heuristic(neighbor, goal)
                heapq.heappush(open_heap, (priority, neighbor))
                came_from[neighbor] = (current, length_m, route_id)

    if goal not in cost_so_far:
        return [], 0.0, 0.0, []

    path_nodes: List[int] = [goal]
    path_routes: List[Optional[str]] = []
    total_length = 0.0
    node_cursor = goal
    while node_cursor != start:
        parent, length_m, route_id = came_from[node_cursor]
        total_length += length_m
        path_nodes.append(parent)
        path_routes.append(route_id)
        node_cursor = parent

    path_nodes.reverse()
    path_routes.reverse()
    return path_nodes, total_length, cost_so_far[goal], path_routes


@router.get("/nodes", response_model=List[schemas.RoadNodeRead])
def list_nodes(db: Session = Depends(get_db)):
    return db.query(models.RoadNode).order_by(models.RoadNode.id).all()


@router.get("/edges", response_model=List[schemas.RoadEdgeRead])
def list_edges(db: Session = Depends(get_db)):
    nodes = {n.id: n for n in db.query(models.RoadNode).all()}
    edges = db.query(models.RoadEdge).order_by(models.RoadEdge.id).all()

    result: List[schemas.RoadEdgeRead] = []
    for e in edges:
        from_node = nodes.get(e.from_node_id)
        to_node = nodes.get(e.to_node_id)
        result.append(
            schemas.RoadEdgeRead(
                id=e.id,
                from_node_id=e.from_node_id,
                to_node_id=e.to_node_id,
                from_lat=getattr(from_node, "latitude", None),
                from_lon=getattr(from_node, "longitude", None),
                to_lat=getattr(to_node, "latitude", None),
                to_lon=getattr(to_node, "longitude", None),
                route_id=e.route_id,
                length_m=e.length_m,
                is_bidirectional=e.is_bidirectional,
            )
        )
    return result


@router.post("/path", response_model=schemas.PathResponse)
def find_path(payload: schemas.PathRequest, db: Session = Depends(get_db)):
    nodes = {n.id: n for n in db.query(models.RoadNode).all()}
    edges = db.query(models.RoadEdge).all()

    if payload.start_node_id not in nodes or payload.end_node_id not in nodes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start or end node not found",
        )

    start = payload.start_node_id
    goal = payload.end_node_id

    graph = _build_graph(edges)
    metrics = _latest_route_metrics(db)
    factors = _route_congestion_factors(metrics)

    path_nodes, total_length, total_cost, path_routes = _a_star_path(
        graph,
        nodes,
        start,
        goal,
        factors,
        excluded_routes=None,
    )

    if not path_nodes:
        return schemas.PathResponse(path=[], total_length_m=0.0, total_cost=0.0, message="No path found")

    path_points = _build_path_points(path_nodes, nodes)

    camera_route_rows = (
        db.query(models.Camera.route_id)
        .filter(models.Camera.route_id.isnot(None))
        .distinct()
        .all()
    )
    camera_routes = {row[0] for row in camera_route_rows if row and row[0]}
    high_routes = {route_id for route_id, data in metrics.items() if data.get("level") == "high"}
    avoid_routes = camera_routes.intersection(high_routes)

    primary_route_ids = {route_id for route_id in path_routes if route_id}
    alternate_points: List[schemas.PathPoint] = []
    alternate_length = 0.0
    alternate_cost = 0.0
    message = ""

    if primary_route_ids:
        alt_nodes, alternate_length, alternate_cost, _ = _a_star_path(
            graph,
            nodes,
            start,
            goal,
            factors,
            excluded_routes=primary_route_ids,
        )
        if alt_nodes:
            alternate_points = _build_path_points(alt_nodes, nodes)
            if any(route_id in avoid_routes for route_id in primary_route_ids):
                message = (
                    "Chemin principal traverse une route avec camera et congestion elevee. "
                    "Chemin alternatif propose."
                )
            else:
                message = "Chemin alternatif propose."
        else:
            if any(route_id in avoid_routes for route_id in primary_route_ids):
                message = (
                    "Chemin principal traverse une route avec camera et congestion elevee. "
                    "Aucun chemin alternatif trouve."
                )
            else:
                message = "Aucun chemin alternatif trouve."

    return schemas.PathResponse(
        path=path_points,
        total_length_m=round(total_length, 2),
        total_cost=round(total_cost, 2),
        message=message,
        alternate_path=alternate_points,
        alternate_length_m=round(alternate_length, 2),
        alternate_cost=round(alternate_cost, 2),
    )
