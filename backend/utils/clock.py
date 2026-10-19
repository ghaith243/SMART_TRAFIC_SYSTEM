from datetime import datetime, timezone


def utcnow() -> datetime:
    """Current UTC time as a naive datetime (the schema stores timestamps without time zone)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
