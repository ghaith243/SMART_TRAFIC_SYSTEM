from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import relationship
from backend.utils.clock import utcnow

Base = declarative_base()

# -------------------------------------------------
# Table 'users'
# -------------------------------------------------
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String)
    role = Column(String, default="user")  # "admin" or "user"
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    
    
    

# -------------------------------------------------
# Table 'routes' 
# -------------------------------------------------
class Route(Base):
    __tablename__ = 'routes'
    
    id = Column(String, primary_key=True)  
    name = Column(String, nullable=False)
    length_km = Column(Float)              
    lanes = Column(Integer)
    description = Column(String)
    priority = Column(Integer, default=1)
    created_at = Column(DateTime, default=utcnow)


# -------------------------------------------------
# Table 'cameras' 
# -------------------------------------------------

class Camera(Base):
    __tablename__ = 'cameras'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    camera_code = Column(String, unique=True, nullable=False)
    route_id = Column(String, ForeignKey('routes.id'), index=True)
    name = Column(String, nullable=False)
    source_type = Column(String, nullable=False)  
    source_url = Column(String, nullable=False)
    location_lat = Column(Float)
    location_lon = Column(Float)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)

   
    
    route = relationship("Route", backref="cameras")



# -------------------------------------------------
# Table 'traffic_metrics' (HYPERTABLE Timescale)
# -------------------------------------------------
class TrafficMetric(Base):
    __tablename__ = 'traffic_metrics'
    
    route_id = Column(String, ForeignKey('routes.id'), primary_key=True, nullable=False)
    timestamp = Column(DateTime, primary_key=True, nullable=False)  
    camera_id = Column(Integer, ForeignKey('cameras.id'), index=True)
    vehicle_count = Column(Integer, nullable=False)
    avg_speed = Column(Float, default=0.0)
    congestion_level = Column(String, nullable=False)
    congestion_score = Column(Float, nullable=False)
    processing_time = Column(Float, nullable=False)
    created_at = Column(DateTime, default=utcnow)

    route = relationship("Route", backref="traffic_metrics")
    camera = relationship("Camera", backref="traffic_metrics")


# -------------------------------------------------
# Table 'vehicle_detections'
# -------------------------------------------------
class VehicleDetection(Base):
    __tablename__ = 'vehicle_detections'
    
    id = Column(Integer, primary_key=True, autoincrement=True)

    route_id = Column(String, nullable=False)
    metric_timestamp = Column(DateTime, nullable=False)

    vehicle_type = Column(String, nullable=False)
    confidence = Column(Float, nullable=False)
    bbox_x1 = Column(Integer)
    bbox_y1 = Column(Integer)
    bbox_x2 = Column(Integer)
    bbox_y2 = Column(Integer)
    track_id = Column(Integer)
    created_at = Column(DateTime, default=utcnow)

    # No foreign key to traffic_metrics: TimescaleDB 2.11 does not support foreign keys that
    # reference a hypertable (every insert would fail). Rows are deleted explicitly instead.
    __table_args__ = (
        Index('idx_vehicle_detections_metric', 'route_id', 'metric_timestamp'),
    )

    metric = relationship(
        "TrafficMetric",
        backref="vehicle_detections",
        primaryjoin="and_(foreign(VehicleDetection.route_id)==TrafficMetric.route_id, "
                    "foreign(VehicleDetection.metric_timestamp)==TrafficMetric.timestamp)",
        viewonly=True,
    )


# -------------------------------------------------
# Table 'traffic_incidents'
# -------------------------------------------------
class TrafficIncident(Base):
    __tablename__ = 'traffic_incidents'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    route_id = Column(String, ForeignKey('routes.id'), nullable=False, index=True)
    incident_type = Column(String, nullable=False) 
    severity = Column(String, nullable=False)       # 'low', 'medium', 'high', 'critical'
    message = Column(String, nullable=False)
    detected_at = Column(DateTime, nullable=False)
    started_at = Column(DateTime)
    ended_at = Column(DateTime)
    source = Column(String, default='analyzer')
    created_at = Column(DateTime, default=utcnow)

    route = relationship("Route", backref="traffic_incidents")


# -------------------------------------------------
# Table 'traffic_predictions'
# -------------------------------------------------
class TrafficPrediction(Base):
    __tablename__ = 'traffic_predictions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    route_id = Column(String, ForeignKey('routes.id'), nullable=False)
    prediction_time = Column(DateTime, nullable=False)
    target_timestamp = Column(DateTime, nullable=False)
    horizon_minutes = Column(Integer, nullable=False)
    predicted_vehicle_count = Column(Integer)
    predicted_congestion_level = Column(String)
    model_name = Column(String)
    created_at = Column(DateTime, default=utcnow)

    # The chatbot asks for the latest prediction of a route at a given horizon.
    __table_args__ = (
        Index('ix_traffic_predictions_route_horizon_time', 'route_id', 'horizon_minutes', 'prediction_time'),
    )

    route = relationship("Route", backref="traffic_predictions")


# -------------------------------------------------
# Table 'road_nodes'
# -------------------------------------------------
class RoadNode(Base):
    __tablename__ = 'road_nodes'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String, unique=True, nullable=False)  
    name = Column(String)
    latitude = Column(Float)
    longitude = Column(Float)
    created_at = Column(DateTime, default=utcnow)


# -------------------------------------------------
# Table 'road_edges'
# -------------------------------------------------
class RoadEdge(Base):
    __tablename__ = 'road_edges'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    from_node_id = Column(Integer, ForeignKey('road_nodes.id'), nullable=False, index=True)
    to_node_id = Column(Integer, ForeignKey('road_nodes.id'), nullable=False, index=True)
    route_id = Column(String, ForeignKey('routes.id'), index=True)
    length_m = Column(Float, nullable=False)
    base_travel_time_sec = Column(Integer)
    is_bidirectional = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)

    from_node = relationship("RoadNode", foreign_keys=[from_node_id])
    to_node = relationship("RoadNode", foreign_keys=[to_node_id])
    route = relationship("Route", backref="road_edges")
