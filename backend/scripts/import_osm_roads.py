import argparse
import math
import xml.etree.ElementTree as ET

from backend.database import SessionLocal
from backend import models


ALLOWED_HIGHWAYS = {
    "motorway",
    "trunk",
    "primary",
    "secondary",
    "tertiary",
    "unclassified",
    "residential",
    "service",
    "living_street",
    "motorway_link",
    "trunk_link",
    "primary_link",
    "secondary_link",
    "tertiary_link",
}


def haversine_m(lat1, lon1, lat2, lon2):
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return radius * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))


def parse_oneway(tags):
    value = (tags.get("oneway") or "").strip().lower()
    if value in ("yes", "true", "1"):
        return True, False
    if value == "-1":
        return True, True
    if value in ("no", "false", "0"):
        return False, False
    return False, False


def parse_osm(file_path):
    nodes = {}
    ways = []
    for _, elem in ET.iterparse(file_path, events=("end",)):
        if elem.tag == "node":
            try:
                osm_id = int(elem.attrib["id"])
                lat = float(elem.attrib["lat"])
                lon = float(elem.attrib["lon"])
            except (KeyError, ValueError):
                elem.clear()
                continue
            nodes[osm_id] = (lat, lon)
            elem.clear()
        elif elem.tag == "way":
            tags = {}
            node_ids = []
            for child in list(elem):
                if child.tag == "nd":
                    ref = child.attrib.get("ref")
                    if ref:
                        try:
                            node_ids.append(int(ref))
                        except ValueError:
                            continue
                elif child.tag == "tag":
                    key = child.attrib.get("k")
                    val = child.attrib.get("v")
                    if key:
                        tags[key] = val
            highway = tags.get("highway")
            if highway in ALLOWED_HIGHWAYS and node_ids:
                ways.append({"node_ids": node_ids, "tags": tags})
            elem.clear()
    return nodes, ways


def keep_largest_component(nodes, ways):
    """Keep only the ways of the largest connected network (union-find over consecutive nodes).

    OSM extracts contain small isolated fragments (private service roads, one-way stubs cut by the
    bounding box). A route request that snaps to one of them could never reach the rest of the city.
    """
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for way in ways:
        ids = [n for n in way["node_ids"] if n in nodes]
        for a, b in zip(ids, ids[1:]):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

    sizes = {}
    for node_id in list(parent):
        root = find(node_id)
        sizes[root] = sizes.get(root, 0) + 1
    if not sizes:
        return ways
    biggest = max(sizes, key=sizes.get)

    kept = []
    for way in ways:
        ids = [n for n in way["node_ids"] if n in nodes]
        if ids and find(ids[0]) == biggest:
            kept.append(way)
    print(f"Kept the largest connected network: {len(kept)} of {len(ways)} ways ({sizes[biggest]} of {len(parent)} nodes).")
    return kept


def import_osm(args):
    nodes, ways = parse_osm(args.file)
    if not args.keep_all:
        ways = keep_largest_component(nodes, ways)
    used_nodes = set()
    for way in ways:
        for node_id in way["node_ids"]:
            if node_id in nodes:
                used_nodes.add(node_id)

    session = SessionLocal()
    try:
        if args.clear:
            session.query(models.RoadEdge).delete()
            session.query(models.RoadNode).delete()
            session.commit()

        osm_to_db = {}
        db_nodes = []
        for node_id in used_nodes:
            lat_lon = nodes.get(node_id)
            if not lat_lon:
                continue
            lat, lon = lat_lon
            code = f"{args.prefix}{node_id}"
            db_node = models.RoadNode(code=code, name=None, latitude=lat, longitude=lon)
            db_nodes.append(db_node)
            osm_to_db[node_id] = db_node

        session.add_all(db_nodes)
        session.flush()

        db_edges = []
        for way in ways:
            node_ids = [nid for nid in way["node_ids"] if nid in osm_to_db]
            if len(node_ids) < 2:
                continue
            is_oneway, reverse = parse_oneway(way["tags"])
            for idx in range(len(node_ids) - 1):
                a = osm_to_db[node_ids[idx]]
                b = osm_to_db[node_ids[idx + 1]]
                if reverse:
                    from_node, to_node = b, a
                else:
                    from_node, to_node = a, b
                length_m = haversine_m(
                    from_node.latitude,
                    from_node.longitude,
                    to_node.latitude,
                    to_node.longitude,
                )
                db_edges.append(
                    models.RoadEdge(
                        from_node_id=from_node.id,
                        to_node_id=to_node.id,
                        route_id=None,
                        length_m=round(length_m, 2),
                        is_bidirectional=not is_oneway,
                    )
                )

        session.add_all(db_edges)
        session.commit()

        print(f"Imported {len(db_nodes)} nodes and {len(db_edges)} edges from OSM.")
    finally:
        session.close()


def parse_args():
    parser = argparse.ArgumentParser(description="Import OSM roads into road_nodes/road_edges.")
    parser.add_argument("--file", required=True, help="Path to .osm XML file.")
    parser.add_argument("--clear", action="store_true", help="Delete existing road_nodes/road_edges first.")
    parser.add_argument("--prefix", default="OSM", help="Prefix for road_nodes.code.")
    parser.add_argument(
        "--keep-all",
        action="store_true",
        help="Keep isolated fragments too (default: only the largest connected network).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    import_osm(parse_args())
