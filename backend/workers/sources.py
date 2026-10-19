import logging
from pathlib import Path

from ..config.settings import STATIC_DIR, VIDEO_BASE_PATH

logger = logging.getLogger(__name__)

NETWORK_SOURCE_TYPES = ("rtsp", "http", "https")


def resolve_source(source_type: str, source_url: str) -> str:
    """
    rtsp/http(s): the URL is used as is.
    local: a file name or relative path inside VIDEO_BASE_PATH ("static/videos/x.mp4" is accepted as an
    alias of "x.mp4"). Anything that would leave the videos folder (absolute paths, "..") is refused
    and resolves to "" so the worker cannot be pointed at arbitrary files on the host.
    """
    if not source_url:
        return ""

    if source_type in NETWORK_SOURCE_TYPES:
        return source_url

    base = Path(VIDEO_BASE_PATH).resolve()
    norm = source_url.replace("\\", "/")
    if norm.startswith("static/"):
        candidate = Path(STATIC_DIR) / norm[len("static/"):]
    else:
        candidate = base / norm

    resolved = candidate.resolve()
    if not resolved.is_relative_to(base):
        logger.warning("Refusing local video source outside the videos folder: %r", source_url)
        return ""
    return str(resolved)
