import ipaddress
import logging
import time
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from ..database import get_db
from ..services.redis_camera_service import redis_client
from ..utils.security import decode_token_payload

logger = logging.getLogger(__name__)

_bearer = HTTPBearer(auto_error=False)
_REVOKED_PREFIX = "revoked:"


def client_ip(request: Request) -> str:
    """Real client address: X-Forwarded-For is honoured only when the peer is a trusted proxy."""
    peer = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and settings.TRUSTED_PROXIES:
        try:
            peer_ip = ipaddress.ip_address(peer)
        except ValueError:
            return peer
        if any(peer_ip in network for network in settings.TRUSTED_PROXIES):
            first = forwarded.split(",")[0].strip()
            try:
                return str(ipaddress.ip_address(first))
            except ValueError:
                return peer
    return peer


def revoke_token(payload: Dict[str, Any]) -> None:
    jti = payload.get("jti")
    exp = payload.get("exp")
    if not jti:
        return
    ttl = max(1, int(exp - time.time())) if isinstance(exp, (int, float)) else settings.JWT_EXPIRE_MINUTES * 60
    try:
        redis_client.setex(_REVOKED_PREFIX + jti, ttl, "1")
    except RedisError as exc:
        logger.warning("Could not record token revocation (%s)", exc)


def _is_revoked(payload: Dict[str, Any]) -> bool:
    jti = payload.get("jti")
    if not jti:
        return False
    try:
        return redis_client.exists(_REVOKED_PREFIX + jti) == 1
    except RedisError as exc:
        logger.warning("Revocation list unavailable (%s); accepting token", exc)
        return False


def get_token_payload(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> Dict[str, Any]:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated!",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    payload = decode_token_payload(credentials.credentials)
    if not payload or not payload.get("sub") or _is_revoked(payload):
        raise unauthorized
    return payload


def get_current_user(
    payload: Dict[str, Any] = Depends(get_token_payload),
    db: Session = Depends(get_db),
) -> models.User:
    user = db.query(models.User).filter(models.User.username == payload["sub"]).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated!",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_admin(user: models.User = Depends(get_current_user)) -> models.User:
    # The role is read from the database, not from the token, so a demoted admin loses access immediately.
    if (user.role or "").lower() != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required!")
    return user
