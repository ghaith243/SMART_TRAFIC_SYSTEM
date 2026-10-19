import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

import jwt

from ..config import settings

PBKDF2_ALGORITHM = "pbkdf2_sha256"
PBKDF2_ITERATIONS = 600_000


def _pbkdf2(password: str, salt: str, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = _pbkdf2(password, salt, PBKDF2_ITERATIONS)
    return f"{PBKDF2_ALGORITHM}${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, hashed_password: Optional[str]) -> bool:
    if not hashed_password:
        return False

    parts = hashed_password.split("$")

    # Current format: pbkdf2_sha256$<iterations>$<salt>$<digest>
    if len(parts) == 4 and parts[0] == PBKDF2_ALGORITHM:
        _, iterations, salt, stored_hash = parts
        try:
            candidate = _pbkdf2(password, salt, int(iterations))
        except ValueError:
            return False
        return secrets.compare_digest(candidate, stored_hash)

    # Legacy format: <salt>$<sha256(salt + password)>
    if len(parts) == 2:
        salt, stored_hash = parts
        candidate = hashlib.sha256(f"{salt}{password}".encode()).hexdigest()
        return secrets.compare_digest(candidate, stored_hash)

    return False


def needs_rehash(hashed_password: Optional[str]) -> bool:
    if not hashed_password:
        return True
    parts = hashed_password.split("$")
    return not (len(parts) == 4 and parts[0] == PBKDF2_ALGORITHM and parts[1] == str(PBKDF2_ITERATIONS))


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
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "jti": secrets.token_hex(16),  # lets /auth/logout revoke this exact token
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token_payload(token: str) -> Optional[Dict[str, Any]]:
    """Verified claims of a token, or None when the signature or expiry is invalid."""
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.InvalidTokenError:
        return None


def decode_access_token(token: str) -> Tuple[Optional[str], Optional[str]]:
    payload = decode_token_payload(token)
    if not payload:
        return None, None
    return payload.get("sub"), payload.get("role")
