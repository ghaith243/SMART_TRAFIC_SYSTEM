from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from .. import models
from .. import schemas

router = APIRouter(
    prefix="/routes",
    tags=["routes"],
)


@router.get("/", response_model=List[schemas.RouteRead])
def list_routes(db: Session = Depends(get_db)):
    routes = db.query(models.Route).order_by(models.Route.priority, models.Route.id).all()
    return routes


@router.get("/{route_id}", response_model=schemas.RouteRead)
def get_route(route_id: str, db: Session = Depends(get_db)):
    route = db.query(models.Route).filter(models.Route.id == route_id).first()
    if not route:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Route {route_id} non trouvée",
        )
    return route


@router.post("/", response_model=schemas.RouteRead, status_code=status.HTTP_201_CREATED)
def create_route(route_in: schemas.RouteCreate, db: Session = Depends(get_db)):
    # Vérifier si l'ID existe déjà
    existing = db.query(models.Route).filter(models.Route.id == route_in.id).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Une route avec l'id {route_in.id} existe déjà.",
        )

    route = models.Route(
        id=route_in.id,
        name=route_in.name,
        length_km=route_in.length_km,
        lanes=route_in.lanes,
        description=route_in.description,
        priority=route_in.priority,
    )
    db.add(route)
    db.commit()
    db.refresh(route)
    return route


@router.put("/{route_id}", response_model=schemas.RouteRead)
def update_route(route_id: str, route_update: schemas.RouteUpdate, db: Session = Depends(get_db)):
    route = db.query(models.Route).filter(models.Route.id == route_id).first()
    if not route:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Route {route_id} non trouvée",
        )

    # Appliquer uniquement les champs fournis
    update_data = route_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(route, key, value)

    db.commit()
    db.refresh(route)
    return route


@router.delete("/{route_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_route(route_id: str, db: Session = Depends(get_db)):
    route = db.query(models.Route).filter(models.Route.id == route_id).first()
    if not route:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Route {route_id} non trouvée",
        )

    db.delete(route)
    db.commit()
    return None
