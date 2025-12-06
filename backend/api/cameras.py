from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from ..schemas.camera_schemas import CameraFrame  # Assurez-vous d'importer CameraFrame si nécessaire
from ..database import get_db
from ..models import Camera, Route
from ..schemas.camera_schemas import CameraCreate, CameraUpdate, CameraResponse
from ..messaging.rabbitmq_camera import publish_camera_command
from ..services.redis_camera_service import get_latest_frame

router = APIRouter(
    prefix="/cameras",
    tags=["cameras"],
)

# ---------- LIST CAMERAS WITH ADDITIONAL FIELDS ---------- 
@router.get("/", response_model=List[CameraResponse])
def list_cameras(db: Session = Depends(get_db)):
    cameras = db.query(Camera).order_by(Camera.id).all()

    # Ajouter les données supplémentaires (congestion, vehicle_count, avg_speed)
    camera_list_with_metrics = []
    for camera in cameras:
        # Récupérer la dernière image de la caméra pour obtenir les informations calculées
        frame = get_latest_frame(camera.camera_code)
        
        if frame:
            congestion_level = frame.congestion_level
            vehicle_count = frame.vehicle_count
            avg_speed_kmh = frame.avg_speed_kmh
        else:
            congestion_level = "N/A"
            vehicle_count = 0
            avg_speed_kmh = 0.0
        
        # Ajouter les informations à chaque caméra
        camera_list_with_metrics.append(
            {
                "id": camera.id,
                "camera_code": camera.camera_code,
                "name": camera.name,
                "route_id": camera.route_id,
                "source_type": camera.source_type,
                "source_url": camera.source_url,
                "is_active": camera.is_active,
                "congestion_level": congestion_level,  # Niveau de congestion
                "vehicle_count": vehicle_count,  # Nombre de véhicules
                "avg_speed_kmh": avg_speed_kmh,  # Vitesse moyenne
            }
        )

    return camera_list_with_metrics


# ---------- GET CAMERA BY CODE ---------- 
@router.get("/{camera_code}", response_model=CameraResponse)
def get_camera(camera_code: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera {camera_code} not found")
    
    # Récupérer les dernières informations de la caméra
    frame = get_latest_frame(camera_code)
    
    # Ajoutez les informations calculées (s'il y en a)
    if frame:
        camera.congestion_level = frame.congestion_level
        camera.vehicle_count = frame.vehicle_count
        camera.avg_speed_kmh = frame.avg_speed_kmh
    else:
        camera.congestion_level = "N/A"
        camera.vehicle_count = 0
        camera.avg_speed_kmh = 0.0

    return camera
    # ---------- GET CAMERA BY NAME ----------
@router.get("/by-name/{camera_name}", response_model=CameraResponse)
def get_camera_by_name(camera_name: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.name == camera_name).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera with name {camera_name} not found")
    
    # Récupérer les dernières informations de la caméra
    frame = get_latest_frame(camera.camera_code)
    
    # Ajoutez les informations calculées (s'il y en a)
    if frame:
        camera.congestion_level = frame.congestion_level
        camera.vehicle_count = frame.vehicle_count
        camera.avg_speed_kmh = frame.avg_speed_kmh
    else:
        camera.congestion_level = "N/A"
        camera.vehicle_count = 0
        camera.avg_speed_kmh = 0.0

    return camera



# ---------- CREATE CAMERA ---------- 
@router.post("/", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(camera: CameraCreate, db: Session = Depends(get_db)):
    # Vérifier si le code de la caméra existe déjà
    existing_camera = db.query(Camera).filter(Camera.camera_code == camera.camera_code).first()
    if existing_camera:
        raise HTTPException(status_code=400, detail="Camera code already exists")

    # Vérifier si la route existe
    route = db.query(Route).filter(Route.id == camera.route_id).first()
    if not route:
        raise HTTPException(status_code=400, detail="Route not found")

    # Créer une nouvelle caméra
    new_camera = Camera(
        camera_code=camera.camera_code,
        name=camera.name,
        route_id=camera.route_id,
        source_type=camera.source_type,
        source_url=camera.source_url,
        is_active=camera.is_active
    )

    db.add(new_camera)
    db.commit()
    db.refresh(new_camera)

    return new_camera


# ---------- UPDATE CAMERA ---------- 
@router.put("/{camera_code}", response_model=CameraResponse)
def update_camera(camera_code: str, camera_data: CameraUpdate, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera {camera_code} not found")

    # Mettre à jour les champs
    if camera_data.name:
        camera.name = camera_data.name
    if camera_data.route_id:
        camera.route_id = camera_data.route_id
    if camera_data.source_type:
        camera.source_type = camera_data.source_type
    if camera_data.source_url:
        camera.source_url = camera_data.source_url
    if camera_data.is_active is not None:
        camera.is_active = camera_data.is_active

    db.commit()
    db.refresh(camera)

    return camera


# ---------- DELETE CAMERA ---------- 
@router.delete("/{camera_code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_camera(camera_code: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_code == camera_code).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera {camera_code} not found")

    db.delete(camera)
    db.commit()

    return {"message": "Camera deleted successfully"}


# ---------- START LIVE ---------- 
@router.post("/{camera_code}/start-live", status_code=status.HTTP_202_ACCEPTED)
def start_live(camera_code: str):
    publish_camera_command(camera_code, "start_stream")
    return {"status": "QUEUED", "camera_code": camera_code, "message": "Live stream requested"}


# ---------- STOP LIVE ---------- 
@router.post("/{camera_code}/stop-live", status_code=status.HTTP_202_ACCEPTED)
def stop_live(camera_code: str):
    publish_camera_command(camera_code, "stop_stream")
    return {"status": "QUEUED", "camera_code": camera_code, "message": "Live stop requested"}


# ---------- SNAPSHOT ---------- 
@router.post("/{camera_code}/snapshot", status_code=status.HTTP_202_ACCEPTED)
def snapshot(camera_code: str):
    publish_camera_command(camera_code, "snapshot")
    return {"status": "QUEUED", "camera_code": camera_code, "message": "Snapshot requested"}


# ---------- LATEST FRAME ---------- 
@router.get("/{camera_code}/latest-frame", response_model=CameraFrame)
def latest_frame(camera_code: str):
    frame = get_latest_frame(camera_code)
    if not frame:
        raise HTTPException(status_code=404, detail=f"No frame for camera {camera_code}")
    return frame
@router.get("/{camera_name}/stream")
def stream_camera(camera_code: str):
    """
    Flux vidéo 'live-like' pour une caméra.
    """
    video_path = f"/SMART_TRAFFIC_SYSTEM/static/{camera_name}.mp4"  # Mettre à jour le chemin de la vidéo pour chaque caméra
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="Video not found")

    def iter_video_file():
        """Lire le fichier vidéo en continu."""
        with open(video_path, "rb") as f:
            chunk = f.read(1024 * 1024)  # 1 MB chunks
            while chunk:
                yield chunk
                chunk = f.read(1024 * 1024)

    return StreamingResponse(iter_video_file(), media_type="video/mp4")
