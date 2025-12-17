# backend/init_db.py
from .database import Base, engine
from . import models  

def main():
    Base.metadata.create_all(bind=engine)
    print("[INIT_DB] Tables created/verified")

if __name__ == "__main__":
    main()
