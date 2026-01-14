import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, Tuple

import jwt

from ..config import settings


def hash_password(password: str) -> str:
    
    salt = secrets.token_hex(16)
    digest = hashlib.sha256(f"{salt}{password}".encode()).hexdigest()
    return f"{salt}${digest}"


def verify_password(password: str, hashed_password: str) -> bool:
    
    try:
        salt, stored_hash = hashed_password.split("$", 1)
    except ValueError:
        return False

    candidate = hashlib.sha256(f"{salt}{password}".encode()).hexdigest()
    return secrets.compare_digest(candidate, stored_hash)


def role_destination(role: str) -> str:
    
    if role and role.lower() == "admin":
        return "/admin/routes"
    return "/user"


def create_access_token(
    username: str,
    role: str,
    expires_minutes: Optional[int] = None,
) -> str:
    
    expire_minutes = expires_minutes or settings.JWT_EXPIRE_MINUTES
    now = datetime.utcnow()
    payload = {
        "sub": username,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expire_minutes)).timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token


def decode_access_token(token: str) -> Tuple[Optional[str], Optional[str]]:
    
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return payload.get("sub"), payload.get("role")
    except jwt.InvalidTokenError:
        return None, None
