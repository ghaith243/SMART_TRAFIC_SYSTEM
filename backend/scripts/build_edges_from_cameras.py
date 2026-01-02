import argparse
import math
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy import or_

from ..database import SessionLocal, init_db
from ..models import Camera, RoadEdge, RoadNode, Route


LINK_THRESHOLD_M = 1200.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius * c


def ensure_node(db, code: str, name: str, lat: float, lon: float) -> RoadNode:
    node = db.query(RoadNode).filter_by(code=code).first()
    if not node:
        node = RoadNode(code=code, name=name, latitude=lat, longitude=lon)
        db.add(node)
        db.flush()
        return node

    updated = False
    if name and node.name != name:
        node.name = name
        updated = True
    if node.latitude is None or abs(node.latitude - lat) > 0.00001:
        node.latitude = lat
        updated = True
    if node.longitude is None or abs(node.longitude - lon) > 0.00001:
        node.longitude = lon
        updated = True
    if updated:
        db.flush()
    return node


def ensure_edge(db, from_id: int, to_id: int, route_id: Optional[str], length_m: float) -> None:
    query = db.query(RoadEdge)
    if route_id is None:
        query = query.filter(RoadEdge.route_id.is_(None))
    else:
        query = query.filter(RoadEdge.route_id == route_id)

    existing = (
        query.filter(
            or_(
                (RoadEdge.from_node_id == from_id) & (RoadEdge.to_node_id == to_id),
                (RoadEdge.from_node_id == to_id) & (RoadEdge.to_node_id == from_id),
            )
        )
        .first()
    )
    if existing:
        updated = False
        if abs(existing.length_m - length_m) > 0.5:
            existing.length_m = round(length_m, 2)
            updated = True
        if existing.base_travel_time_sec is None:
            base_speed_mps = 13.89
            existing.base_travel_time_sec = int(round(length_m / base_speed_mps)) if length_m > 0 else None
            updated = True
        if updated:
            db.flush()
        return

    base_speed_mps = 13.89  # ~50 km/h
    base_time = int(round(length_m / base_speed_mps)) if length_m > 0 else None
    db.add(
        RoadEdge(
            from_node_id=from_id,
            to_node_id=to_id,
            route_id=route_id,
            length_m=round(length_m, 2),
            base_travel_time_sec=base_time,
            is_bidirectional=True,
        )
    )


def sort_cameras(cameras: List[Camera]) -> List[Camera]:
    lats = [c.location_lat for c in cameras if c.location_lat is not None]
    lons = [c.location_lon for c in cameras if c.location_lon is not None]
    if not lats or not lons:
        return cameras
    if (max(lats) - min(lats)) >= (max(lons) - min(lons)):
        return sorted(cameras, key=lambda c: c.location_lat)
    return sorted(cameras, key=lambda c: c.location_lon)


def nearest_cross_route_links(
    cameras: Iterable[Camera], threshold_m: float
) -> List[Tuple[Camera, Camera, float]]:
    cams = [c for c in cameras if c.location_lat is not None and c.location_lon is not None]
    links: List[Tuple[Camera, Camera, float]] = []
    for cam in cams:
        nearest = None
        nearest_dist = None
        for other in cams:
            if other.route_id == cam.route_id:
                continue
            dist = haversine_m(
                cam.location_lat,
                cam.location_lon,
                other.location_lat,
                other.location_lon,
            )
            if nearest_dist is None or dist < nearest_dist:
                nearest_dist = dist
                nearest = other
        if nearest and nearest_dist is not None and nearest_dist <= threshold_m:
            links.append((cam, nearest, nearest_dist))
    return links


def update_route_lengths(db, route_ids: Iterable[str]) -> None:
    for route_id in route_ids:
        route_obj = db.query(Route).filter_by(id=route_id).first()
        if not route_obj:
            continue
        total_m = sum(edge.length_m for edge in db.query(RoadEdge).filter_by(route_id=route_id).all())
        route_obj.length_km = round(total_m / 1000.0, 3)


def build_from_cameras(link_threshold_m: float) -> None:
    init_db()
    db = SessionLocal()
    try:
        cameras = (
            db.query(Camera)
            .filter(Camera.location_lat.isnot(None))
            .filter(Camera.location_lon.isnot(None))
            .filter(Camera.route_id.isnot(None))
            .all()
        )
        if not cameras:
            print("No cameras with coordinates + route_id found.")
            return

        node_by_camera: Dict[str, RoadNode] = {}
        cams_by_route: Dict[str, List[Camera]] = defaultdict(list)
        for cam in cameras:
            code = f"CAM_{cam.camera_code}"
            name = cam.name or cam.camera_code
            node = ensure_node(db, code, name, cam.location_lat, cam.location_lon)
            node_by_camera[cam.camera_code] = node
            cams_by_route[cam.route_id].append(cam)

        for route_id, cams in cams_by_route.items():
            ordered = sort_cameras(cams)
            for idx in range(len(ordered) - 1):
                a = ordered[idx]
                b = ordered[idx + 1]
                node_a = node_by_camera[a.camera_code]
                node_b = node_by_camera[b.camera_code]
                length_m = haversine_m(a.location_lat, a.location_lon, b.location_lat, b.location_lon)
                ensure_edge(db, node_a.id, node_b.id, route_id, length_m)

        links = nearest_cross_route_links(cameras, link_threshold_m)
        for cam, other, dist in links:
            node_a = node_by_camera[cam.camera_code]
            node_b = node_by_camera[other.camera_code]
            ensure_edge(db, node_a.id, node_b.id, None, dist)

        update_route_lengths(db, cams_by_route.keys())
        db.commit()
        print("Edges built from cameras successfully.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build road nodes + edges from cameras.")
    parser.add_argument(
        "--link-threshold-m",
        type=float,
        default=LINK_THRESHOLD_M,
        help="Max distance (meters) to link cameras from different routes.",
    )
    args = parser.parse_args()
    build_from_cameras(args.link_threshold_m)
