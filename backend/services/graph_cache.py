"""In-memory copy of the road graph (nodes + adjacency) shared by the path finder and the chatbot.

Loading 10k+ ORM objects on every request was the main cost of /map/path and /chat/ask. The graph
is loaded with lightweight column queries and kept for GRAPH_CACHE_TTL_SEC seconds (0 disables
the cache). A lookup for a node that is not in the cached copy triggers one early reload, so a
graph that was just imported is picked up without waiting for the TTL.
"""
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..utils.text import normalize_text

GRAPH_CACHE_TTL_SEC = float(os.getenv("GRAPH_CACHE_TTL_SEC", "60"))
_MIN_RELOAD_INTERVAL_SEC = 1.0

# (neighbor_id, length_m, route_id)
Adjacency = Dict[int, List[Tuple[int, float, str]]]
# (from_node_id, to_node_id, length_m, route_id, is_bidirectional)
EdgeRec = Tuple[int, int, float, str, bool]


@dataclass(frozen=True)
class NodeRec:
    id: int
    code: Optional[str]
    name: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    norm_code: str = ""
    norm_name: str = ""

    @property
    def has_position(self) -> bool:
        return self.latitude is not None and self.longitude is not None


@dataclass
class RoadGraph:
    nodes: Dict[int, NodeRec] = field(default_factory=dict)
    edges: List[EdgeRec] = field(default_factory=list)
    adjacency: Adjacency = field(default_factory=dict)
    loaded_at: float = 0.0


_lock = threading.Lock()
_graph: Optional[RoadGraph] = None


def build_adjacency(edges: Iterable[EdgeRec]) -> Adjacency:
    adjacency: Adjacency = {}
    for from_id, to_id, length_m, route_id, bidirectional in edges:
        if length_m is None or length_m <= 0:
            continue
        adjacency.setdefault(from_id, []).append((to_id, length_m, route_id or ""))
        if bidirectional:
            adjacency.setdefault(to_id, []).append((from_id, length_m, route_id or ""))
    return adjacency


def load_graph(db: Session) -> RoadGraph:
    node_rows = db.execute(
        select(
            models.RoadNode.id,
            models.RoadNode.code,
            models.RoadNode.name,
            models.RoadNode.latitude,
            models.RoadNode.longitude,
        )
    ).all()
    edge_rows = db.execute(
        select(
            models.RoadEdge.from_node_id,
            models.RoadEdge.to_node_id,
            models.RoadEdge.length_m,
            models.RoadEdge.route_id,
            models.RoadEdge.is_bidirectional,
        )
    ).all()

    nodes = {
        row.id: NodeRec(
            id=row.id,
            code=row.code,
            name=row.name,
            latitude=row.latitude,
            longitude=row.longitude,
            norm_code=normalize_text(row.code or ""),
            norm_name=normalize_text(row.name or ""),
        )
        for row in node_rows
    }
    edges: List[EdgeRec] = [
        (row.from_node_id, row.to_node_id, row.length_m, row.route_id or "", bool(row.is_bidirectional))
        for row in edge_rows
    ]
    return RoadGraph(nodes=nodes, edges=edges, adjacency=build_adjacency(edges), loaded_at=time.time())


def get_graph(db: Session, required_nodes: Iterable[int] = ()) -> RoadGraph:
    """Return the cached graph, reloading it when it is older than the TTL or misses a required node."""
    global _graph
    now = time.time()
    with _lock:
        cached = _graph
        fresh = cached is not None and GRAPH_CACHE_TTL_SEC > 0 and (now - cached.loaded_at) < GRAPH_CACHE_TTL_SEC
        if fresh:
            missing = any(node_id not in cached.nodes for node_id in required_nodes)
            if not missing or (now - cached.loaded_at) < _MIN_RELOAD_INTERVAL_SEC:
                return cached
        graph = load_graph(db)
        if GRAPH_CACHE_TTL_SEC > 0:
            _graph = graph
        return graph


def invalidate() -> None:
    global _graph
    with _lock:
        _graph = None
