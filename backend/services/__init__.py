from .redis_camera_service import (
    store_latest_frame,
    get_latest_frame,
    store_latest_annotated_jpeg,
    get_latest_annotated_jpeg,
)

__all__ = [
    "store_latest_frame",
    "get_latest_frame",
    "store_latest_annotated_jpeg",
    "get_latest_annotated_jpeg",
]
