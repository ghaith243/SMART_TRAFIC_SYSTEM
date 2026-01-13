# backend/init_db.py
from sqlalchemy import text
from .database import Base, engine
from . import models  # noqa: F401 (force import models)

def main():
    Base.metadata.create_all(bind=engine)

    # Timescale: extension + hypertable
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb;"))
        conn.execute(text("""
            SELECT create_hypertable(
                'traffic_metrics',
                'timestamp',
                if_not_exists => TRUE
            );
        """))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_road_nodes_lat_lon ON road_nodes (latitude, longitude);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_road_nodes_lon_lat ON road_nodes (longitude, latitude);"))

    print("[INIT_DB] Tables created/verified + Timescale hypertable ensured")

if __name__ == "__main__":
    main()
