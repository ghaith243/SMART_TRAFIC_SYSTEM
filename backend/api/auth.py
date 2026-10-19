from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..config import settings
from ..database import get_db
from ..utils import rate_limit
from ..utils.security import (
    hash_password,
    verify_password,
    needs_rehash,
    role_destination,
    create_access_token,
)
from .deps import client_ip, get_current_user, get_token_payload, revoke_token


router = APIRouter(
    prefix="/auth",
    tags=["auth"],
)


def _too_many_attempts(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"Too many attempts. Try again in {retry_after} seconds.",
        headers={"Retry-After": str(retry_after)},
    )


def _check_ip_limit(request: Request) -> str:
    """Backstop against scripted abuse, keyed on the real client address (see TRUSTED_PROXIES)."""
    ip = client_ip(request)
    verdict = rate_limit.hit(f"auth:ip:{ip}", settings.AUTH_IP_LIMIT_PER_MINUTE, 60)
    if not verdict.allowed:
        raise _too_many_attempts(verdict.retry_after)
    return ip


def _auth_response(user: models.User) -> schemas.AuthResponse:
    token = create_access_token(username=user.username, role=user.role)
    return schemas.AuthResponse(
        user=schemas.UserRead.model_validate(user),
        destination=role_destination(user.role),
        token=schemas.TokenData(access_token=token, role=user.role),
    )


def _find_user(db: Session, credentials: schemas.UserLogin):
    if credentials.email:
        return (
            db.query(models.User)
            .filter(func.lower(models.User.email) == credentials.email)
            # Old rows may differ only by case: prefer the exact (lower-case) spelling.
            .order_by((models.User.email == credentials.email).desc(), models.User.id)
            .first()
        )
    return db.query(models.User).filter(models.User.username == credentials.username).first()


@router.post("/signup", response_model=schemas.AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(user_in: schemas.UserCreate, request: Request, db: Session = Depends(get_db)):
    _check_ip_limit(request)

    existing = (
        db.query(models.User)
        .filter(
            (models.User.username == user_in.username)
            | (func.lower(models.User.email) == user_in.email)
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This username or email already exists!",
        )

    # Self-registration always creates a regular user; admins are created from ADMIN_* settings.
    new_user = models.User(
        username=user_in.username,
        email=user_in.email,
        hashed_password=hash_password(user_in.password),
        role="user",
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return _auth_response(new_user)


@router.post("/login", response_model=schemas.AuthResponse)
def login(credentials: schemas.UserLogin, request: Request, db: Session = Depends(get_db)):
    ip = _check_ip_limit(request)

    user = _find_user(db, credentials)
    # Attempts are counted per account AND per client address: an attacker cannot lock a victim out
    # from elsewhere, and parallel guesses cannot slip past the limit (the counter is an atomic INCR).
    account = f"user:{user.id}" if user else f"id:{(credentials.email or credentials.username or '').lower()}"
    account_key = f"auth:fail:{account}:{ip}"
    verdict = rate_limit.hit(account_key, settings.LOGIN_MAX_FAILURES, settings.LOGIN_FAILURE_WINDOW_SECONDS)
    if not verdict.allowed:
        raise _too_many_attempts(verdict.retry_after)

    if not user or not user.is_active or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials or inactive account!",
        )

    rate_limit.reset(account_key)

    if needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(credentials.password)
        db.commit()
        db.refresh(user)

    return _auth_response(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: Dict[str, Any] = Depends(get_token_payload)):
    """Revokes the presented token until its natural expiry."""
    revoke_token(payload)
    return None


@router.get("/me", response_model=schemas.UserRead)
def me(current_user: models.User = Depends(get_current_user)):
    return current_user
