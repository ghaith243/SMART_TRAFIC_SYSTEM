# backend/database.py

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import SQLAlchemyError

from .config.settings import DATABASE_URL
from .models import Base

# Engine global
engine = create_engine(DATABASE_URL, future=True)

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    """
    Initialise la base de données :
    - crée les tables qui n'existent pas encore (users, traffic_metrics, etc.)
    """
    try:
        Base.metadata.create_all(bind=engine)

    except SQLAlchemyError as e:

        raise


def get_db():
    """
    Dépendance FastAPI pour obtenir une session DB.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
