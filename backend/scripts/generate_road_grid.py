import argparse
import math

from backend.database import SessionLocal
from backend import models
from backend.utils.clock import utcnow


def haversine_m(lat1, lon1, lat2, lon2):
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return radius * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))


def build_grid(min_lat, max_lat, min_lon, max_lon, spacing_m):
    lat_step = spacing_m / 111320.0
    avg_lat = (min_lat + max_lat) / 2.0
    lon_step = spacing_m / (111320.0 * math.cos(math.radians(avg_lat)))

    grid = []
    lat = min_lat
    row_idx = 0
    while lat <= max_lat + 1e-12:
        row = []
        lon = min_lon
        col_idx = 0
        while lon <= max_lon + 1e-12:
            row.append((row_idx, col_idx, lat, lon))
            lon += lon_step
            col_idx += 1
        grid.append(row)
        lat += lat_step
        row_idx += 1
    return grid


def load_cameras(session):
    cams = session.query(models.Camera).all()
    result = []
    for cam in cams:
        if cam.location_lat is None or cam.location_lon is None:
            continue
        result.append(
            {
                "lat": float(cam.location_lat),
                "lon": float(cam.location_lon),
                "route_id": cam.route_id,
            }
        )
    return result


def nearest_camera_route(cameras, lat, lon):
    best_route = None
    best_dist = None
    for cam in cameras:
        route_id = cam.get("route_id")
        if not route_id:
            continue
        dist = haversine_m(lat, lon, cam["lat"], cam["lon"])
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_route = route_id
    return best_route


def generate(args):
    session = SessionLocal()
    try:
        if args.clear:
            session.query(models.RoadEdge).delete()
            session.query(models.RoadNode).delete()
            session.commit()

        cameras = load_cameras(session) if args.use_camera_routes else []
        grid = build_grid(args.min_lat, args.max_lat, args.min_lon, args.max_lon, args.spacing_m)

        prefix = args.prefix
        if not prefix:
            prefix = f"GRID{utcnow().strftime('%Y%m%d%H%M')}"

        nodes = []
        node_grid = []
        for row in grid:
            row_nodes = []
            for row_idx, col_idx, lat, lon in row:
                code = f"{prefix}_{row_idx:03d}_{col_idx:03d}"
                node = models.RoadNode(
                    code=code,
                    name=f"Grid {row_idx}-{col_idx}",
                    latitude=lat,
                    longitude=lon,
                )
                nodes.append(node)
                row_nodes.append(node)
            node_grid.append(row_nodes)

        session.add_all(nodes)
        session.flush()

        edges = []
        rows = len(node_grid)
        cols = len(node_grid[0]) if rows else 0
        for r in range(rows):
            for c in range(cols):
                current = node_grid[r][c]
                if c + 1 < cols:
                    right = node_grid[r][c + 1]
                    mid_lat = (current.latitude + right.latitude) / 2.0
                    mid_lon = (current.longitude + right.longitude) / 2.0
                    route_id = nearest_camera_route(cameras, mid_lat, mid_lon) if cameras else None
                    length_m = haversine_m(current.latitude, current.longitude, right.latitude, right.longitude)
                    edges.append(
                        models.RoadEdge(
                            from_node_id=current.id,
                            to_node_id=right.id,
                            route_id=route_id,
                            length_m=round(length_m, 2),
                            is_bidirectional=True,
                        )
                    )
                if r + 1 < rows:
                    down = node_grid[r + 1][c]
                    mid_lat = (current.latitude + down.latitude) / 2.0
                    mid_lon = (current.longitude + down.longitude) / 2.0
                    route_id = nearest_camera_route(cameras, mid_lat, mid_lon) if cameras else None
                    length_m = haversine_m(current.latitude, current.longitude, down.latitude, down.longitude)
                    edges.append(
                        models.RoadEdge(
                            from_node_id=current.id,
                            to_node_id=down.id,
                            route_id=route_id,
                            length_m=round(length_m, 2),
                            is_bidirectional=True,
                        )
                    )

        session.add_all(edges)
        session.commit()

        print(
            f"Created {len(nodes)} nodes and {len(edges)} edges "
            f"(rows={rows}, cols={cols}, spacing_m={args.spacing_m})."
        )
    finally:
        session.close()


def parse_args():
    parser = argparse.ArgumentParser(description="Generate a grid of road nodes/edges.")
    parser.add_argument("--min-lat", type=float, required=True)
    parser.add_argument("--max-lat", type=float, required=True)
    parser.add_argument("--min-lon", type=float, required=True)
    parser.add_argument("--max-lon", type=float, required=True)
    parser.add_argument("--spacing-m", type=float, default=250.0)
    parser.add_argument("--prefix", type=str, default="")
    parser.add_argument("--clear", action="store_true", help="Delete existing road_nodes/road_edges first.")
    parser.add_argument(
        "--use-camera-routes",
        action="store_true",
        help="Assign route_id by nearest camera (if available).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    generate(parse_args())
