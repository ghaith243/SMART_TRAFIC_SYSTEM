from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class RoadNodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class RoadEdgeRead(BaseModel):
    id: int
    from_node_id: int
    to_node_id: int
    from_lat: Optional[float] = None
    from_lon: Optional[float] = None
    to_lat: Optional[float] = None
    to_lon: Optional[float] = None
    route_id: Optional[str] = None
    length_m: float
    is_bidirectional: bool


class PathRequest(BaseModel):
    start_node_id: int
    end_node_id: int
    use_congestion: bool = True


class PathPoint(BaseModel):
    node_id: int
    latitude: float
    longitude: float


class PathResponse(BaseModel):
    path: List[PathPoint]
    total_length_m: float
    total_cost: float
    message: str = ""
    alternate_path: List[PathPoint] = Field(default_factory=list)
    alternate_length_m: float = 0.0
    alternate_cost: float = 0.0
