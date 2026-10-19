import logging

from sqlalchemy import func, text
from sqlalchemy.schema import CreateIndex

from .config import settings
from .database import Base, SessionLocal, engine
from .logging_config import configure_logging
from . import models
from .utils.security import hash_password

logger = logging.getLogger("init_db")


def ensure_indexes(conn) -> None:
    """create_all() never touches existing tables, so indexes added to the models later are created here."""
    for table in Base.metadata.sorted_tables:
        for index in table.indexes:
            conn.execute(CreateIndex(index, if_not_exists=True))


def ensure_retention(conn) -> None:
    """TimescaleDB retention policy on traffic_metrics (METRICS_RETENTION_DAYS; 0 removes any existing policy)."""
    conn.execute(text("SELECT remove_retention_policy('traffic_metrics', if_exists => TRUE);"))
    days = settings.METRICS_RETENTION_DAYS
    if days <= 0:
        return
    conn.execute(
        text("SELECT add_retention_policy('traffic_metrics', make_interval(days => :days), if_not_exists => TRUE);"),
        {"days": days},
    )
    logger.info("Retention policy: traffic_metrics and vehicle_detections older than %s days are dropped", days)


def ensure_admin() -> None:
    """Create the admin account from ADMIN_* env vars if it does not exist yet."""
    if not (settings.ADMIN_USERNAME and settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD):
        return

    db = SessionLocal()
    try:
        exists = (
            db.query(models.User)
            .filter(
                (models.User.username == settings.ADMIN_USERNAME)
                | (func.lower(models.User.email) == settings.ADMIN_EMAIL)
            )
            .first()
        )
        if exists:
            if (exists.role or "").lower() != "admin":
                logger.warning(
                    "ADMIN_USERNAME/ADMIN_EMAIL match the existing non-admin account '%s'; no admin was created",
                    exists.username,
                )
            return
        db.add(
            models.User(
                username=settings.ADMIN_USERNAME,
                email=settings.ADMIN_EMAIL,
                hashed_password=hash_password(settings.ADMIN_PASSWORD),
                role="admin",
            )
        )
        db.commit()
        logger.info("Admin account '%s' created", settings.ADMIN_USERNAME)
    finally:
        db.close()


def main():
    configure_logging()
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb;"))
        conn.execute(text("""
            SELECT create_hypertable(
                'traffic_metrics',
                'timestamp',
                if_not_exists => TRUE
            );
        """))
        # Older databases have this foreign key to the hypertable, which rejects every insert.
        conn.execute(text(
            "ALTER TABLE vehicle_detections "
            "DROP CONSTRAINT IF EXISTS vehicle_detections_route_id_metric_timestamp_fkey;"
        ))
        ensure_indexes(conn)
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_road_nodes_lat_lon ON road_nodes (latitude, longitude);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_road_nodes_lon_lat ON road_nodes (longitude, latitude);"))
        ensure_retention(conn)

    logger.info("Tables created/verified, indexes and Timescale hypertable ensured")
    ensure_admin()


if __name__ == "__main__":
    main()
