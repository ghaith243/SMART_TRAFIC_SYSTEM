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

    print("[INIT_DB] Tables created/verified + Timescale hypertable ensured")

if __name__ == "__main__":
    main()
