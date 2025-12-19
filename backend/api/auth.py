from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..utils import (
    hash_password,
    verify_password,
    role_destination,
    create_access_token,
    decode_access_token,
)

router = APIRouter(
    prefix="/auth",
    tags=["auth"],
)


@router.post("/signup", response_model=schemas.AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(user_in: schemas.UserCreate, db: Session = Depends(get_db)):
    existing = (
        db.query(models.User)
        .filter(
            (models.User.username == user_in.username)
            | (models.User.email == user_in.email)
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ce nom d'utilisateur ou cet email existe déjà.",
        )

    new_user = models.User(
        username=user_in.username,
        email=user_in.email,
        hashed_password=hash_password(user_in.password),
        role=user_in.role or "user",
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    token = create_access_token(username=new_user.username, role=new_user.role)
    _, token_role = decode_access_token(token)

    return schemas.AuthResponse(
        user=schemas.UserRead.model_validate(new_user),
        destination=role_destination(token_role or new_user.role),
        token=schemas.TokenData(access_token=token, role=token_role or new_user.role),
    )


@router.post("/login", response_model=schemas.AuthResponse)
def login(credentials: schemas.UserLogin, db: Session = Depends(get_db)):
    if credentials.email:
        user = db.query(models.User).filter(models.User.email == credentials.email).first()
    else:
        user = db.query(models.User).filter(models.User.username == credentials.username).first()

    if not user or not user.is_active or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants invalides ou compte inactif.",
        )

    token = create_access_token(username=user.username, role=user.role)
    _, token_role = decode_access_token(token)

    return schemas.AuthResponse(
        user=schemas.UserRead.model_validate(user),
        destination=role_destination(token_role or user.role),
        token=schemas.TokenData(access_token=token, role=token_role or user.role),
    )
