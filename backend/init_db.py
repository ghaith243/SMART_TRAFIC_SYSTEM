# backend/init_db.py
from sqlalchemy import text
from .database import Base, engine
from . import models  # noqa: F401 (force import models)

def main():
    Base.metadata.create_all(bind=engine)

    # Timescale: extension + hypertable
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb;"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_road_nodes_lat_lon ON road_nodes (latitude, longitude);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_road_nodes_lon_lat ON road_nodes (longitude, latitude);"))

        # Global lock to avoid double init (backend/worker)
        conn.execute(text("SELECT pg_advisory_lock(123456);"))

        is_hypertable = conn.execute(text("""
            SELECT EXISTS (
                SELECT 1
                FROM timescaledb_information.hypertables
                WHERE hypertable_name = 'traffic_metrics'
            );
        """)).scalar()

        if not is_hypertable:
            has_rows = conn.execute(
                text("SELECT EXISTS (SELECT 1 FROM traffic_metrics LIMIT 1);")
            ).scalar()

            if has_rows:
                print("traffic_metrics has rows; skipping hypertable conversion.")
            else:
                try:
                    conn.execute(text("""
                        SELECT create_hypertable(
                            'traffic_metrics',
                            'timestamp',
                            if_not_exists => TRUE,
                            migrate_data => FALSE
                        );
                    """))
                except Exception as exc:
                    if "cannot truncate a table referenced in a foreign key constraint" in str(exc):
                        print("Skipping hypertable conversion due to FK constraints.")
                    else:
                        raise

        conn.execute(text("SELECT pg_advisory_unlock(123456);"))


if __name__ == "__main__":
    main()
