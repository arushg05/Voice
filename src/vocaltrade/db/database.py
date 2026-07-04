import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Default matches the port docker-compose exposes (5433 on the host)
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://vocaltrade:vocalpassword@localhost:5433/vocaltrade_db")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
