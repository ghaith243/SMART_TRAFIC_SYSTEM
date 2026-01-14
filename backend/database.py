from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import SQLAlchemyError

from .config.settings import DATABASE_URL
from .models import Base

engine = create_engine(DATABASE_URL, future=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
   
    try:
        Base.metadata.create_all(bind=engine)

    except SQLAlchemyError as e:

        raise


def get_db():
    
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
