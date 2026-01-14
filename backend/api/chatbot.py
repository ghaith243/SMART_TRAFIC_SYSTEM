import re
import unicodedata
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from .. import models, schemas
from ..services.redis_camera_service import get_latest_frame, get_latest_frames_bulk
from . import map as map_api

router = APIRouter(prefix="/chat", tags=["chatbot"])

_NON_WORD_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)
_MULTI_SPACE_RE = re.compile(r"\s+")
_SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}
_STOP_WORDS = {
    "a",
    "au",
    "aux",
    "ce",
    "dans",
    "de",
    "des",
    "du",
    "est",
    "il",
    "je",
    "la",
    "le",
    "les",
    "min",
    "mins",
    "minutes",
    "que",
    "qui",
    "rue",
    "un",
    "une",
    "veux",
    "voudrais",
    "souhaite",
    "avenue",
    "av",
    "boulevard",
    "bd",
    "route",
    "road",
    "street",
    "st",
    "aller",
    "vers",
    "y",
}
_TRIP_RE = re.compile(r"\b(?:de|depuis|from)\s+(.+?)\s+(?:a|vers|to)\s+(.+)")


def _normalize_text(text: str) -> str:
    text = text.lower().strip()
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = _NON_WORD_RE.sub(" ", text)
    return _MULTI_SPACE_RE.sub(" ", text).strip()


def _extract_horizon_minutes(text: str) -> Optional[int]:
    match = re.search(r"\b(?:dans|dici)\s+(\d{1,3})\s*(?:min|mins|minutes|mn|m)\b", text)
    if not match:
        return None
    return int(match.group(1))


def _node_label(node: Optional[models.RoadNode]) -> Optional[str]:
    if not node:
        return None
    return node.name or node.code or f"node {node.id}"


def _route_label(route: Optional[models.Route]) -> Optional[str]:
    if not route:
        return None
    return route.name or route.id


def _camera_label(camera: Optional[models.Camera]) -> Optional[str]:
    if not camera:
        return None
    return camera.name or camera.camera_code or f"camera {camera.id}"


def _tokenize(text: str) -> List[str]:
    tokens = _normalize_text(text).split()
    return [tok for tok in tokens if tok and tok not in _STOP_WORDS]


def _dedupe_routes(route_ids: List[str]) -> List[str]:
    seen = set()
    result = []
    for route_id in route_ids:
        if route_id and route_id not in seen:
            seen.add(route_id)
            result.append(route_id)
    return result


def _level_from_score(score: Optional[float]) -> Optional[str]:
    if score is None:
        return None
    if score < 0.25:
        return "low"
    if score < 0.5:
        return "medium"
    if score < 0.75:
        return "high"
    return "critical"


def _level_from_ratio(ratio: float) -> str:
    if ratio < 1.2:
        return "low"
    if ratio < 1.6:
        return "medium"
    if ratio < 2.3:
        return "high"
    return "critical"


def _pick_max_level(levels: List[str]) -> Optional[str]:
    best = None
    best_score = -1
    for level in levels:
        if not level:
            continue
        score = _SEVERITY_ORDER.get(level.lower(), -1)
        if score > best_score:
            best = level.lower()
            best_score = score
    return best


def _get_latest_metric(db: Session, route_id: str) -> Optional[models.TrafficMetric]:
    return (
        db.query(models.TrafficMetric)
        .filter(models.TrafficMetric.route_id == route_id)
        .order_by(models.TrafficMetric.timestamp.desc())
        .first()
    )


def _get_prediction(db: Session, route_id: str, horizon_minutes: int) -> Optional[models.TrafficPrediction]:
    return (
        db.query(models.TrafficPrediction)
        .filter(models.TrafficPrediction.route_id == route_id)
        .filter(models.TrafficPrediction.horizon_minutes == horizon_minutes)
        .order_by(models.TrafficPrediction.target_timestamp.desc())
        .first()
    )


def _level_from_metric(metric: Optional[models.TrafficMetric]) -> Optional[str]:
    if not metric:
        return None
    if metric.congestion_level:
        return metric.congestion_level.lower()
    if metric.congestion_score is not None:
        return _level_from_score(float(metric.congestion_score))
    if metric.vehicle_count is not None:
        score = min(float(metric.vehicle_count) / 30.0, 1.0)
        return _level_from_score(score)
    return None


def _camera_match_score(tokens: List[str], camera_text: str) -> int:
    if not tokens or not camera_text:
        return 0
    joined = " ".join(tokens)
    if joined and joined in camera_text:
        return 100 + len(joined)
    score = 0
    for token in tokens:
        if token and token in camera_text:
            score += 10 + len(token)
    return score


def _find_camera_match(
    normalized: str,
    cameras: List[models.Camera],
    route_lookup: Dict[str, models.Route],
) -> Optional[models.Camera]:
    tokens = _tokenize(normalized)
    if not tokens:
        return None
    best = None
    best_score = 0
    for cam in cameras:
        route = route_lookup.get(cam.route_id or "")
        text = " ".join(
            [
                cam.name or "",
                cam.camera_code or "",
                (route.name if route else "") or "",
                (route.description if route else "") or "",
                (route.id if route else "") or "",
            ]
        )
        cam_text = _normalize_text(text)
        score = _camera_match_score(tokens, cam_text)
        if score > best_score:
            best_score = score
            best = cam
    if best_score <= 0:
        return None
    return best


def _find_node_hits(normalized: str, nodes: List[models.RoadNode]) -> List[Tuple[int, int, models.RoadNode]]:
    hits: List[Tuple[int, int, models.RoadNode]] = []
    for node in nodes:
        if node.code:
            code = _normalize_text(node.code)
            if code:
                if len(code) <= 2:
                    pattern = rf"\b{re.escape(code)}\b"
                    for match in re.finditer(pattern, normalized):
                        hits.append((match.start(), len(code), node))
                else:
                    idx = normalized.find(code)
                    if idx >= 0:
                        hits.append((idx, len(code), node))
        if node.name:
            name = _normalize_text(node.name)
            if name and len(name) >= 3:
                idx = normalized.find(name)
                if idx >= 0:
                    hits.append((idx, len(name), node))
    hits.sort(key=lambda item: (item[0], -item[1]))
    result: List[Tuple[int, int, models.RoadNode]] = []
    seen = set()
    for idx, length, node in hits:
        if node.id in seen:
            continue
        seen.add(node.id)
        result.append((idx, length, node))
    return result


def _find_route_hits(normalized: str, routes: List[models.Route]) -> List[Tuple[int, int, models.Route]]:
    hits: List[Tuple[int, int, models.Route]] = []
    for route in routes:
        if route.id:
            key = _normalize_text(route.id)
            if key:
                if len(key) <= 2:
                    pattern = rf"\b{re.escape(key)}\b"
                    for match in re.finditer(pattern, normalized):
                        hits.append((match.start(), len(key), route))
                else:
                    idx = normalized.find(key)
                    if idx >= 0:
                        hits.append((idx, len(key), route))
        if route.name:
            name = _normalize_text(route.name)
            if name and len(name) >= 3:
                idx = normalized.find(name)
                if idx >= 0:
                    hits.append((idx, len(name), route))
        if route.description:
            desc = _normalize_text(route.description)
            if desc and len(desc) >= 3:
                idx = normalized.find(desc)
                if idx >= 0:
                    hits.append((idx, len(desc), route))
    hits.sort(key=lambda item: (item[0], -item[1]))
    result: List[Tuple[int, int, models.Route]] = []
    seen = set()
    for idx, length, route in hits:
        if route.id in seen:
            continue
        seen.add(route.id)
        result.append((idx, length, route))
    return result


def _extract_trip_phrases(normalized: str) -> Tuple[Optional[str], Optional[str]]:
    match = _TRIP_RE.search(normalized)
    if not match:
        return None, None
    start = match.group(1).strip()
    end = match.group(2).strip()
    return start or None, end or None


def _phrase_contains(phrase: str, key: str) -> bool:
    if not phrase or not key:
        return False
    if len(key) <= 2:
        return bool(re.search(rf"\b{re.escape(key)}\b", phrase))
    return key in phrase


def _match_node_from_phrase(phrase: Optional[str], nodes: List[models.RoadNode]) -> Optional[models.RoadNode]:
    if not phrase:
        return None
    normalized = _normalize_text(phrase)
    if not normalized:
        return None
    best = None
    best_score = 0
    for node in nodes:
        for raw in (node.code, node.name):
            key = _normalize_text(raw or "")
            if not key:
                continue
            if _phrase_contains(normalized, key):
                score = len(key)
                if score > best_score:
                    best_score = score
                    best = node
    return best


def _match_route_from_phrase(phrase: Optional[str], routes: List[models.Route]) -> Optional[models.Route]:
    if not phrase:
        return None
    normalized = _normalize_text(phrase)
    if not normalized:
        return None
    best = None
    best_score = 0
    for route in routes:
        for raw in (route.id, route.name, route.description):
            key = _normalize_text(raw or "")
            if not key:
                continue
            if _phrase_contains(normalized, key):
                score = len(key)
                if score > best_score:
                    best_score = score
                    best = route
    return best


def _best_camera_for_route(
    cameras: List[models.Camera],
    route_id: Optional[str],
) -> Tuple[Optional[models.Camera], Optional[object], Optional[str]]:
    if not route_id:
        return None, None, None

    route_cameras = [cam for cam in cameras if cam.route_id == route_id and cam.camera_code]
    frames = get_latest_frames_bulk([cam.camera_code for cam in route_cameras]) if route_cameras else {}

    best_cam = None
    best_frame = None
    best_level = None
    best_score = -1
    for cam in route_cameras:
        frame = frames.get(cam.camera_code)
        if not frame:
            continue
        level = (frame.congestion_level or "").lower()
        if not level or level == "n/a":
            continue
        score = _SEVERITY_ORDER.get(level, -1)
        if score > best_score:
            best_score = score
            best_cam = cam
            best_frame = frame
            best_level = level

    return best_cam, best_frame, best_level


def _nearest_node(nodes: List[models.RoadNode], lat: float, lon: float) -> Optional[models.RoadNode]:
    best = None
    best_dist = None
    for node in nodes:
        if node.latitude is None or node.longitude is None:
            continue
        dist = map_api._haversine_m(lat, lon, node.latitude, node.longitude)
        if best_dist is None or dist < best_dist:
            best = node
            best_dist = dist
    return best


def _nodes_for_route(
    route_id: str,
    edges: List[models.RoadEdge],
    nodes_by_id: Dict[int, models.RoadNode],
    cameras: List[models.Camera],
) -> List[models.RoadNode]:
    node_ids: set[int] = set()
    for edge in edges:
        if edge.route_id == route_id:
            node_ids.add(edge.from_node_id)
            node_ids.add(edge.to_node_id)

    nodes = []
    for node_id in node_ids:
        node = nodes_by_id.get(node_id)
        if node and node.latitude is not None and node.longitude is not None:
            nodes.append(node)

    if nodes:
        return nodes

    candidates = [n for n in nodes_by_id.values() if n.latitude is not None and n.longitude is not None]
    if not candidates:
        return []

    for cam in cameras:
        if cam.route_id != route_id:
            continue
        if cam.location_lat is None or cam.location_lon is None:
            continue
        nearest = _nearest_node(candidates, cam.location_lat, cam.location_lon)
        if nearest:
            nodes.append(nearest)

    seen = set()
    deduped = []
    for node in nodes:
        if node.id in seen:
            continue
        seen.add(node.id)
        deduped.append(node)
    return deduped


def _pick_closest_node_pair(
    nodes_a: List[models.RoadNode],
    nodes_b: List[models.RoadNode],
) -> Tuple[Optional[models.RoadNode], Optional[models.RoadNode]]:
    best_a = None
    best_b = None
    best_dist = None
    for node_a in nodes_a:
        if node_a.latitude is None or node_a.longitude is None:
            continue
        for node_b in nodes_b:
            if node_b.latitude is None or node_b.longitude is None:
                continue
            dist = map_api._haversine_m(node_a.latitude, node_a.longitude, node_b.latitude, node_b.longitude)
            if best_dist is None or dist < best_dist:
                best_dist = dist
                best_a = node_a
                best_b = node_b
    return best_a, best_b


def _camera_level_for_routes(
    cameras: List[models.Camera],
    route_ids: List[str],
) -> Optional[str]:
    if not route_ids:
        return None

    route_set = set(route_ids)
    route_cameras = [cam for cam in cameras if cam.route_id in route_set and cam.camera_code]
    frames = get_latest_frames_bulk([cam.camera_code for cam in route_cameras]) if route_cameras else {}

    levels: List[str] = []
    for cam in route_cameras:
        frame = frames.get(cam.camera_code)
        if not frame or not frame.congestion_level:
            continue
        level = str(frame.congestion_level).lower()
        if level == "n/a":
            continue
        levels.append(level)
    return _pick_max_level(levels)


def _default_suggestions() -> List[str]:
    return [
        "Demander: de A a B, est-ce qu'il y a un bouchon ?",
        "Demander: trafic sur la route R1 dans 15 min.",
        "Demander: est-ce qu'il y a du trafic a la rue khaznadar ?",
        "Donner votre position (lat/lon) pour un itineraire.",
    ]


@router.post("/ask", response_model=schemas.ChatResponse)
def ask_chat(payload: schemas.ChatRequest, db: Session = Depends(get_db)):
    normalized = _normalize_text(payload.message or "")
    if not normalized:
        return schemas.ChatResponse(
            reply="Message vide. Donne un trajet (de X a Y) ou un nom de route.",
            intent="clarify",
            suggestions=_default_suggestions(),
        )

    horizon = _extract_horizon_minutes(normalized)
    wants_path = bool(re.search(r"\b(de|aller|trajet|chemin|vers)\b", normalized))
    wants_congestion = any(
        token in normalized
        for token in ["embouteillage", "bouchon", "trafic", "congestion", "circulation", "embouteill"]
    )
    mentions_rue = any(token in normalized for token in ["rue", "avenue", "boulevard", "bd"])
    mentions_route = any(token in normalized for token in ["route", "autoroute", "road"])
    mentions_camera = any(token in normalized for token in ["camera", "cam"])

    nodes = db.query(models.RoadNode).all()
    routes = db.query(models.Route).all()
    cameras = db.query(models.Camera).all()
    route_lookup = {r.id: r for r in routes}

    node_hits = _find_node_hits(normalized, nodes)
    route_hits = _find_route_hits(normalized, routes)
    camera_match = _find_camera_match(normalized, cameras, route_lookup)

    origin_phrase, dest_phrase = _extract_trip_phrases(normalized) if wants_path else (None, None)

    origin_node = _match_node_from_phrase(origin_phrase, nodes)
    dest_node = _match_node_from_phrase(dest_phrase, nodes)
    if not origin_node or not dest_node:
        origin_node = node_hits[0][2] if len(node_hits) >= 2 else None
        dest_node = node_hits[1][2] if len(node_hits) >= 2 else None
        if len(node_hits) == 1:
            dest_node = node_hits[0][2]

    route = route_hits[0][2] if route_hits else None
    origin_route = _match_route_from_phrase(origin_phrase, routes)
    dest_route = _match_route_from_phrase(dest_phrase, routes)

    if dest_node and not origin_node and payload.user_lat is not None and payload.user_lon is not None:
        try:
            origin_node = map_api.find_nearest_node(payload.user_lat, payload.user_lon, db=db)
        except Exception:
            origin_node = None

    if origin_node and dest_node and origin_node.id != dest_node.id:
        nodes_by_id: Dict[int, models.RoadNode] = {n.id: n for n in nodes}
        edges = db.query(models.RoadEdge).all()
        graph: Dict[int, List[Tuple[int, float, str]]] = {}
        for edge in edges:
            if edge.length_m is None or edge.length_m <= 0:
                continue
            route_id = edge.route_id or ""
            graph.setdefault(edge.from_node_id, []).append((edge.to_node_id, edge.length_m, route_id))
            if edge.is_bidirectional:
                graph.setdefault(edge.to_node_id, []).append((edge.from_node_id, edge.length_m, route_id))

        factors = map_api._route_congestion_factors(db)
        path_nodes, total_length, total_cost, path_routes = map_api._a_star_path(
            graph,
            nodes_by_id,
            origin_node.id,
            dest_node.id,
            factors,
        )

        if not path_nodes:
            return schemas.ChatResponse(
                reply=f"Je ne trouve pas de chemin entre {_node_label(origin_node)} et {_node_label(dest_node)}.",
                intent="trip_check",
                origin=_node_label(origin_node),
                destination=_node_label(dest_node),
                horizon_minutes=horizon,
                suggestions=_default_suggestions(),
            )

        path_points: List[schemas.PathPoint] = []
        for node_id in path_nodes:
            node = nodes_by_id.get(node_id)
            if node and node.latitude is not None and node.longitude is not None:
                path_points.append(
                    schemas.PathPoint(node_id=node_id, latitude=node.latitude, longitude=node.longitude)
                )

        route_ids = _dedupe_routes(path_routes)
        level = None
        level_source = None
        if horizon is not None and route_ids:
            predicted_levels = []
            for route_id in route_ids:
                prediction = _get_prediction(db, route_id, horizon)
                if prediction and prediction.predicted_congestion_level:
                    predicted_levels.append(prediction.predicted_congestion_level.lower())
            level = _pick_max_level(predicted_levels)
            if level:
                level_source = "prediction"

        if not level and route_ids:
            metric_levels = []
            for route_id in route_ids:
                metric_levels.append(_level_from_metric(_get_latest_metric(db, route_id)))
            level = _pick_max_level([item for item in metric_levels if item])
            if level:
                level_source = "current"

        if not level and factors and total_length > 0:
            ratio = total_cost / total_length
            level = _level_from_ratio(ratio)
            level_source = "ratio"

        is_congested = level in {"high", "critical"} if level else None
        origin_label = _node_label(origin_node)
        dest_label = _node_label(dest_node)

        if level:
            when = f"dans {horizon} min" if horizon is not None and level_source == "prediction" else "maintenant"
            status = "bouchon probable" if is_congested else "circulation plutot fluide"
            reply = f"Trajet {origin_label} -> {dest_label}: niveau {level} {when}. {status}."
        else:
            reply = (
                f"Trajet {origin_label} -> {dest_label} calcule, "
                "mais pas assez de donnees trafic pour estimer le bouchon."
            )

        return schemas.ChatResponse(
            reply=reply,
            intent="trip_check",
            origin=origin_label,
            destination=dest_label,
            horizon_minutes=horizon,
            is_congested=is_congested,
            congestion_level=level,
            route_ids=route_ids,
            path=path_points,
            total_length_m=round(total_length, 2),
            total_cost=round(total_cost, 2),
            suggestions=_default_suggestions(),
        )

    route_start = None
    route_end = None
    if wants_path and origin_route and dest_route and origin_route.id != dest_route.id:
        route_start = origin_route
        route_end = dest_route
    elif wants_path and len(route_hits) >= 2:
        route_start = route_hits[0][2]
        route_end = route_hits[1][2]

    if wants_path and route_start and route_end:
        nodes_by_id: Dict[int, models.RoadNode] = {n.id: n for n in nodes}
        edges = db.query(models.RoadEdge).all()

        origin_candidates = _nodes_for_route(route_start.id, edges, nodes_by_id, cameras)
        dest_candidates = _nodes_for_route(route_end.id, edges, nodes_by_id, cameras)

        if not origin_candidates or not dest_candidates:
            return schemas.ChatResponse(
                reply="Je ne trouve pas de points de route pour ce trajet.",
                intent="trip_check",
                origin=_route_label(route_start),
                destination=_route_label(route_end),
                horizon_minutes=horizon,
                suggestions=_default_suggestions(),
            )

        start_node, end_node = _pick_closest_node_pair(origin_candidates, dest_candidates)
        if not start_node or not end_node or start_node.id == end_node.id:
            return schemas.ChatResponse(
                reply="Je ne peux pas definir un trajet entre ces routes.",
                intent="trip_check",
                origin=_route_label(route_start),
                destination=_route_label(route_end),
                horizon_minutes=horizon,
                suggestions=_default_suggestions(),
            )

        graph: Dict[int, List[Tuple[int, float, str]]] = {}
        for edge in edges:
            if edge.length_m is None or edge.length_m <= 0:
                continue
            route_id = edge.route_id or ""
            graph.setdefault(edge.from_node_id, []).append((edge.to_node_id, edge.length_m, route_id))
            if edge.is_bidirectional:
                graph.setdefault(edge.to_node_id, []).append((edge.from_node_id, edge.length_m, route_id))

        factors = map_api._route_congestion_factors(db)
        path_nodes, total_length, total_cost, path_routes = map_api._a_star_path(
            graph,
            nodes_by_id,
            start_node.id,
            end_node.id,
            factors,
        )

        if not path_nodes:
            return schemas.ChatResponse(
                reply="Je ne trouve pas de chemin entre ces routes.",
                intent="trip_check",
                origin=_route_label(route_start),
                destination=_route_label(route_end),
                horizon_minutes=horizon,
                suggestions=_default_suggestions(),
            )

        path_points: List[schemas.PathPoint] = []
        for node_id in path_nodes:
            node = nodes_by_id.get(node_id)
            if node and node.latitude is not None and node.longitude is not None:
                path_points.append(
                    schemas.PathPoint(node_id=node_id, latitude=node.latitude, longitude=node.longitude)
                )

        route_ids = _dedupe_routes(path_routes)
        level = None
        level_source = None
        if horizon is not None and route_ids:
            predicted_levels = []
            for route_id in route_ids:
                prediction = _get_prediction(db, route_id, horizon)
                if prediction and prediction.predicted_congestion_level:
                    predicted_levels.append(prediction.predicted_congestion_level.lower())
            level = _pick_max_level(predicted_levels)
            if level:
                level_source = "prediction"

        if not level and route_ids:
            camera_level = _camera_level_for_routes(cameras, route_ids)
            if camera_level:
                level = camera_level
                level_source = "camera"

        if not level and route_ids:
            metric_levels = []
            for route_id in route_ids:
                metric_levels.append(_level_from_metric(_get_latest_metric(db, route_id)))
            level = _pick_max_level([item for item in metric_levels if item])
            if level:
                level_source = "current"

        if not level and factors and total_length > 0:
            ratio = total_cost / total_length
            level = _level_from_ratio(ratio)
            level_source = "ratio"

        is_congested = level in {"high", "critical"} if level else None
        origin_label = _route_label(route_start)
        dest_label = _route_label(route_end)

        if level:
            when = f"dans {horizon} min" if horizon is not None and level_source == "prediction" else "maintenant"
            status = "bouchon probable" if is_congested else "circulation plutot fluide"
            reply = f"Trajet {origin_label} -> {dest_label}: niveau {level} {when}. {status}."
        else:
            reply = (
                f"Trajet {origin_label} -> {dest_label} calcule, "
                "mais pas assez de donnees trafic pour estimer le bouchon."
            )

        return schemas.ChatResponse(
            reply=reply,
            intent="trip_check",
            origin=origin_label,
            destination=dest_label,
            horizon_minutes=horizon,
            is_congested=is_congested,
            congestion_level=level,
            route_ids=route_ids,
            path=path_points,
            total_length_m=round(total_length, 2),
            total_cost=round(total_cost, 2),
            suggestions=_default_suggestions(),
        )

    if wants_path and dest_node and not origin_node:
        return schemas.ChatResponse(
            reply="Il me manque votre point de depart. Donne un depart (ex: de A a B) ou ta position.",
            intent="clarify",
            destination=_node_label(dest_node),
            horizon_minutes=horizon,
            suggestions=_default_suggestions(),
        )

    route_intent = bool(route and (mentions_route or re.search(r"\br\d+\b", normalized)))
    if route and route_intent and (wants_congestion or horizon is not None):
        level = None
        if horizon is not None:
            prediction = _get_prediction(db, route.id, horizon)
            if prediction and prediction.predicted_congestion_level:
                level = prediction.predicted_congestion_level.lower()
        best_cam, best_frame, camera_level = _best_camera_for_route(cameras, route.id)
        if not level and camera_level:
            level = camera_level
        if not level:
            level = _level_from_metric(_get_latest_metric(db, route.id))

        is_congested = level in {"high", "critical"} if level else None
        when = f"dans {horizon} min" if horizon is not None else "maintenant"
        route_label = _route_label(route)
        if level:
            status = "bouchon probable" if is_congested else "circulation plutot fluide"
            reply = f"Sur {route_label}: niveau {level} {when}. {status}."
        else:
            reply = f"Pas assez de donnees trafic pour {route_label} {when}."

        return schemas.ChatResponse(
            reply=reply,
            intent="traffic_status",
            horizon_minutes=horizon,
            is_congested=is_congested,
            congestion_level=level,
            route_ids=[route.id],
            camera_code=best_cam.camera_code if best_cam else None,
            camera_name=best_cam.name if best_cam else None,
            camera_route_id=best_cam.route_id if best_cam else None,
            camera_is_active=best_cam.is_active if best_cam else None,
            camera_congestion_level=camera_level if best_cam else None,
            camera_vehicle_count=getattr(best_frame, "vehicle_count", None) if best_frame else None,
            camera_lat=best_cam.location_lat if best_cam else None,
            camera_lon=best_cam.location_lon if best_cam else None,
            suggestions=_default_suggestions(),
        )

    if camera_match and (mentions_rue or mentions_camera or wants_congestion or wants_path or horizon is not None):
        frame = get_latest_frame(camera_match.camera_code)
        route_id = camera_match.route_id

        level = None
        level_source = None
        camera_level = None
        if horizon is not None and route_id:
            prediction = _get_prediction(db, route_id, horizon)
            if prediction and prediction.predicted_congestion_level:
                level = prediction.predicted_congestion_level.lower()
                level_source = "prediction"

        if frame and frame.congestion_level and frame.congestion_level.upper() != "N/A":
            camera_level = frame.congestion_level.lower()
            if not level:
                level = camera_level
                level_source = "camera"

        if not level and route_id:
            level = _level_from_metric(_get_latest_metric(db, route_id))
            if level:
                level_source = "current"

        is_congested = level in {"high", "critical"} if level else None
        when = "maintenant"
        if horizon is not None and level_source == "prediction":
            when = f"dans {horizon} min"

        cam_label = _camera_label(camera_match)
        if level:
            status = "bouchon probable" if is_congested else "circulation plutot fluide"
            reply = f"Camera {cam_label}: niveau {level} {when}. {status}."
        else:
            reply = f"Camera {cam_label}: pas assez de donnees trafic."

        return schemas.ChatResponse(
            reply=reply,
            intent="camera_status",
            horizon_minutes=horizon,
            is_congested=is_congested,
            congestion_level=level,
            route_ids=[route_id] if route_id else [],
            camera_code=camera_match.camera_code,
            camera_name=camera_match.name,
            camera_route_id=route_id,
            camera_is_active=camera_match.is_active,
            camera_congestion_level=camera_level or level,
            camera_vehicle_count=getattr(frame, "vehicle_count", None) if frame else None,
            camera_lat=camera_match.location_lat,
            camera_lon=camera_match.location_lon,
            suggestions=_default_suggestions(),
        )

    if route and (wants_congestion or horizon is not None):
        level = None
        if horizon is not None:
            prediction = _get_prediction(db, route.id, horizon)
            if prediction and prediction.predicted_congestion_level:
                level = prediction.predicted_congestion_level.lower()
        best_cam, best_frame, camera_level = _best_camera_for_route(cameras, route.id)
        if not level and camera_level:
            level = camera_level
        if not level:
            level = _level_from_metric(_get_latest_metric(db, route.id))

        is_congested = level in {"high", "critical"} if level else None
        when = f"dans {horizon} min" if horizon is not None else "maintenant"
        route_label = _route_label(route)
        if level:
            status = "bouchon probable" if is_congested else "circulation plutot fluide"
            reply = f"Sur {route_label}: niveau {level} {when}. {status}."
        else:
            reply = f"Pas assez de donnees trafic pour {route_label} {when}."

        return schemas.ChatResponse(
            reply=reply,
            intent="traffic_status",
            horizon_minutes=horizon,
            is_congested=is_congested,
            congestion_level=level,
            route_ids=[route.id],
            camera_code=best_cam.camera_code if best_cam else None,
            camera_name=best_cam.name if best_cam else None,
            camera_route_id=best_cam.route_id if best_cam else None,
            camera_is_active=best_cam.is_active if best_cam else None,
            camera_congestion_level=camera_level if best_cam else None,
            camera_vehicle_count=getattr(best_frame, "vehicle_count", None) if best_frame else None,
            camera_lat=best_cam.location_lat if best_cam else None,
            camera_lon=best_cam.location_lon if best_cam else None,
            suggestions=_default_suggestions(),
        )

    return schemas.ChatResponse(
        reply="Je peux aider pour l'etat du trafic ou un trajet. Donne un depart + destination ou un nom de route.",
        intent="clarify",
        horizon_minutes=horizon,
        suggestions=_default_suggestions(),
    )
