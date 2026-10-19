from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config.settings import DATABASE_URL
from .models import Base

engine = create_engine(DATABASE_URL, future=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
