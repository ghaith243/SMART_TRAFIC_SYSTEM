import argparse
import math

from backend.database import SessionLocal
from backend import models


def haversine_m(lat1, lon1, lat2, lon2):
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return radius * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))


def load_cameras(session):
    rows = (
        session.query(models.Camera)
        .filter(models.Camera.location_lat.isnot(None))
        .filter(models.Camera.location_lon.isnot(None))
        .filter(models.Camera.route_id.isnot(None))
        .all()
    )
    cameras = []
    for cam in rows:
        cameras.append(
            {
                "lat": float(cam.location_lat),
                "lon": float(cam.location_lon),
                "route_id": cam.route_id,
            }
        )
    return cameras


def nearest_route(cameras, lat, lon):
    best_route = None
    best_dist = None
    for cam in cameras:
        dist = haversine_m(lat, lon, cam["lat"], cam["lon"])
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_route = cam["route_id"]
    return best_route, best_dist


def assign(args):
    session = SessionLocal()
    try:
        cameras = load_cameras(session)
        if not cameras:
            print("No cameras with route_id/lat/lon found. Add cameras first.")
            return

        nodes = {n.id: n for n in session.query(models.RoadNode).all()}
        edges = session.query(models.RoadEdge).all()

        if args.clear:
            for edge in edges:
                edge.route_id = None
            session.flush()

        updated = 0
        skipped = 0
        for edge in edges:
            from_node = nodes.get(edge.from_node_id)
            to_node = nodes.get(edge.to_node_id)
            if not from_node or not to_node:
                skipped += 1
                continue
            if from_node.latitude is None or from_node.longitude is None:
                skipped += 1
                continue
            if to_node.latitude is None or to_node.longitude is None:
                skipped += 1
                continue

            mid_lat = (from_node.latitude + to_node.latitude) / 2.0
            mid_lon = (from_node.longitude + to_node.longitude) / 2.0
            route_id, dist = nearest_route(cameras, mid_lat, mid_lon)
            if not route_id:
                skipped += 1
                continue
            if args.max_distance_m and dist is not None and dist > args.max_distance_m:
                skipped += 1
                continue
            edge.route_id = route_id
            updated += 1

        session.commit()
        print(f"Updated {updated} edges. Skipped {skipped} edges.")
    finally:
        session.close()


def parse_args():
    parser = argparse.ArgumentParser(description="Assign road_edge.route_id by nearest camera.")
    parser.add_argument("--clear", action="store_true", help="Clear existing route_id before assigning.")
    parser.add_argument(
        "--max-distance-m",
        type=float,
        default=0.0,
        help="Max distance in meters to assign a route_id (0 = no limit).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.max_distance_m == 0.0:
        args.max_distance_m = None
    assign(args)
