import heapq
import math
import os
from typing import Dict, List, Tuple

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from ..database import get_db
from .. import models, schemas

router = APIRouter(prefix="/map", tags=["map"])

CONGESTION_SCORE_WEIGHT = float(os.getenv("CONGESTION_SCORE_WEIGHT", "3.0"))
VEHICLE_COUNT_WEIGHT = float(os.getenv("VEHICLE_COUNT_WEIGHT", "0.08"))
MAX_VEHICLE_FACTOR = float(os.getenv("MAX_VEHICLE_FACTOR", "3.0"))


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius * c


def _route_congestion_factors(db: Session) -> Dict[str, float]:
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

    factors: Dict[str, float] = {}
    for row in rows:
        if row.congestion_score is not None:
            factor = 1.0 + max(0.0, float(row.congestion_score)) * CONGESTION_SCORE_WEIGHT
        elif row.vehicle_count is not None:
            factor = 1.0 + min(float(row.vehicle_count) * VEHICLE_COUNT_WEIGHT, MAX_VEHICLE_FACTOR)
        else:
            level = (row.congestion_level or "").lower()
            factor = {"low": 1.0, "medium": 1.6, "high": 2.6, "critical": 3.2}.get(level, 1.0)

        factors[row.route_id] = factor

    return factors


def _a_star_path(
    graph: Dict[int, List[Tuple[int, float, str]]],
    nodes: Dict[int, models.RoadNode],
    start: int,
    goal: int,
    factors: Dict[str, float],
) -> Tuple[List[int], float, float, List[str]]:
    def heuristic(a_id: int, b_id: int) -> float:
        a = nodes.get(a_id)
        b = nodes.get(b_id)
        if not a or not b:
            return 0.0
        if a.latitude is None or a.longitude is None or b.latitude is None or b.longitude is None:
            return 0.0
        return _haversine_m(a.latitude, a.longitude, b.latitude, b.longitude)

    open_heap: List[Tuple[float, int]] = [(0.0, start)]
    came_from: Dict[int, Tuple[int, float, str]] = {}
    cost_so_far: Dict[int, float] = {start: 0.0}

    while open_heap:
        _, current = heapq.heappop(open_heap)

        if current == goal:
            break

        for neighbor, length_m, route_id in graph.get(current, []):
            factor = factors.get(route_id, 1.0)
            edge_cost = (length_m or 0.0) * factor
            new_cost = cost_so_far[current] + edge_cost

            if neighbor not in cost_so_far or new_cost < cost_so_far[neighbor]:
                cost_so_far[neighbor] = new_cost
                priority = new_cost + heuristic(neighbor, goal)
                heapq.heappush(open_heap, (priority, neighbor))
                came_from[neighbor] = (current, length_m or 0.0, route_id)

    if goal not in cost_so_far:
        return [], 0.0, 0.0, []

    path_nodes: List[int] = [goal]
    path_routes: List[str] = []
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

    factors = _route_congestion_factors(db) if payload.use_congestion else {}

    graph: Dict[int, List[Tuple[int, float, str]]] = {}
    for e in edges:
        if e.length_m is None or e.length_m <= 0:
            continue
        graph.setdefault(e.from_node_id, []).append((e.to_node_id, e.length_m, e.route_id))
        if e.is_bidirectional:
            graph.setdefault(e.to_node_id, []).append((e.from_node_id, e.length_m, e.route_id))

    start = payload.start_node_id
    goal = payload.end_node_id

    path_nodes, total_length, total_cost, _ = _a_star_path(graph, nodes, start, goal, factors)

    if not path_nodes:
        return schemas.PathResponse(path=[], total_length_m=0.0, total_cost=0.0, message="No path found")

    path_points = []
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

    return schemas.PathResponse(
        path=path_points,
        total_length_m=round(total_length, 2),
        total_cost=round(total_cost, 2),
        message="Path computed successfully",
    )
