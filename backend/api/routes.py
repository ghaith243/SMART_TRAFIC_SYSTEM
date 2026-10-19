from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import tuple_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import graph_cache
from .. import models
from .. import schemas
from .deps import require_admin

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
            detail=f"Route {route_id} not found!",
        )
    return route


@router.post("/", response_model=schemas.RouteRead, status_code=status.HTTP_201_CREATED)
def create_route(route_in: schemas.RouteCreate, db: Session = Depends(get_db), _admin=Depends(require_admin)):

    existing = db.query(models.Route).filter(models.Route.id == route_in.id).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"A route with the ID {route_in.id} already exists!",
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
def update_route(
    route_id: str, route_update: schemas.RouteUpdate, db: Session = Depends(get_db), _admin=Depends(require_admin)
):
    route = db.query(models.Route).filter(models.Route.id == route_id).first()
    if not route:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Route {route_id} not found!",
        )

    update_data = route_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(route, key, value)

    db.commit()
    db.refresh(route)
    return route


@router.delete("/{route_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_route(route_id: str, db: Session = Depends(get_db), _admin=Depends(require_admin)):
    route = db.query(models.Route).filter(models.Route.id == route_id).first()
    if not route:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Route {route_id} not found!",
        )

    try:
        camera_ids = [
            cid for (cid,) in db.query(models.Camera.id).filter(models.Camera.route_id == route_id).all()
        ]

        db.query(models.VehicleDetection).filter(models.VehicleDetection.route_id == route_id).delete(
            synchronize_session=False
        )
        db.query(models.TrafficMetric).filter(models.TrafficMetric.route_id == route_id).delete(
            synchronize_session=False
        )
        if camera_ids:
            # Metrics of this route's cameras recorded under another route: delete their detections first.
            other_metrics = (
                db.query(models.TrafficMetric.route_id, models.TrafficMetric.timestamp)
                .filter(models.TrafficMetric.camera_id.in_(camera_ids))
                .subquery()
            )
            db.query(models.VehicleDetection).filter(
                tuple_(models.VehicleDetection.route_id, models.VehicleDetection.metric_timestamp).in_(
                    db.query(other_metrics.c.route_id, other_metrics.c.timestamp)
                )
            ).delete(synchronize_session=False)
            db.query(models.TrafficMetric).filter(models.TrafficMetric.camera_id.in_(camera_ids)).delete(
                synchronize_session=False
            )
        db.query(models.TrafficIncident).filter(models.TrafficIncident.route_id == route_id).delete(
            synchronize_session=False
        )
        db.query(models.TrafficPrediction).filter(models.TrafficPrediction.route_id == route_id).delete(
            synchronize_session=False
        )
        db.query(models.RoadEdge).filter(models.RoadEdge.route_id == route_id).delete(
            synchronize_session=False
        )
        db.query(models.Camera).filter(models.Camera.route_id == route_id).delete(
            synchronize_session=False
        )

        db.delete(route)
        db.commit()
        graph_cache.invalidate()  # road_edges of this route are gone
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Route cannot be deleted because it is referenced by other records!",
        )
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Database error while deleting route!")
    return None
