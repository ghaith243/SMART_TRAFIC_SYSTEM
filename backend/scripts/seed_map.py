import math

from sqlalchemy import or_

from ..database import SessionLocal, init_db
from ..models import RoadEdge, RoadNode, Route


NODES = [
    {"code": "KHAZ", "name": "Khaznadar", "lat": 36.8045, "lon": 10.1112},
    {"code": "BARDO", "name": "Bardo", "lat": 36.8093, "lon": 10.1359},
    {"code": "MANOUBA", "name": "Manouba", "lat": 36.8089, "lon": 10.0969},
    {"code": "TUNIS", "name": "Tunis", "lat": 36.8065, "lon": 10.1815},
]

ROUTES = [
    {"id": "R1", "name": "Khaznadar - Bardo", "description": "Khaznadar to Bardo"},
    {"id": "R2", "name": "Bardo - Tunis", "description": "Bardo to Tunis"},
    {"id": "R3", "name": "Khaznadar - Manouba", "description": "Khaznadar to Manouba"},
    {"id": "R4", "name": "Manouba - Tunis", "description": "Manouba to Tunis"},
]

EDGES = [
    ("KHAZ", "BARDO", "R1"),
    ("BARDO", "TUNIS", "R2"),
    ("KHAZ", "MANOUBA", "R3"),
    ("MANOUBA", "TUNIS", "R4"),
]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius * c


def ensure_route(db, route_id: str, name: str, description: str) -> None:
    route = db.query(Route).filter_by(id=route_id).first()
    if route:
        if not route.name:
            route.name = name
        if not route.description:
            route.description = description
        return
    db.add(
        Route(
            id=route_id,
            name=name,
            description=description,
            length_km=0.0,
            lanes=2,
            priority=1,
        )
    )


def ensure_node(db, code: str, name: str, lat: float, lon: float) -> RoadNode:
    node = db.query(RoadNode).filter_by(code=code).first()
    if not node:
        node = RoadNode(code=code, name=name, latitude=lat, longitude=lon)
        db.add(node)
        db.flush()
        return node

    updated = False
    if not node.name:
        node.name = name
        updated = True
    if node.latitude is None:
        node.latitude = lat
        updated = True
    if node.longitude is None:
        node.longitude = lon
        updated = True
    if updated:
        db.flush()
    return node


def ensure_edge(db, from_node_id: int, to_node_id: int, route_id: str, length_m: float) -> None:
    existing = (
        db.query(RoadEdge)
        .filter(RoadEdge.route_id == route_id)
        .filter(
            or_(
                (RoadEdge.from_node_id == from_node_id) & (RoadEdge.to_node_id == to_node_id),
                (RoadEdge.from_node_id == to_node_id) & (RoadEdge.to_node_id == from_node_id),
            )
        )
        .first()
    )
    if existing:
        return

    base_speed_mps = 13.89  # ~50 km/h
    base_time = int(round(length_m / base_speed_mps)) if length_m > 0 else None
    db.add(
        RoadEdge(
            from_node_id=from_node_id,
            to_node_id=to_node_id,
            route_id=route_id,
            length_m=round(length_m, 2),
            base_travel_time_sec=base_time,
            is_bidirectional=True,
        )
    )


def seed_map() -> None:
    init_db()
    db = SessionLocal()
    try:
        for route in ROUTES:
            ensure_route(db, route["id"], route["name"], route["description"])

        node_by_code = {}
        for node in NODES:
            node_by_code[node["code"]] = ensure_node(
                db,
                node["code"],
                node["name"],
                node["lat"],
                node["lon"],
            )

        for from_code, to_code, route_id in EDGES:
            from_node = node_by_code[from_code]
            to_node = node_by_code[to_code]
            length_m = haversine_m(from_node.latitude, from_node.longitude, to_node.latitude, to_node.longitude)
            ensure_edge(db, from_node.id, to_node.id, route_id, length_m)

        for route in ROUTES:
            route_id = route["id"]
            route_obj = db.query(Route).filter_by(id=route_id).first()
            if route_obj and (route_obj.length_km is None or route_obj.length_km == 0):
                total_m = sum(
                    edge.length_m for edge in db.query(RoadEdge).filter_by(route_id=route_id).all()
                )
                route_obj.length_km = round(total_m / 1000.0, 3)

        db.commit()
        print("Seed complete: nodes, routes, and edges ensured.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_map()
