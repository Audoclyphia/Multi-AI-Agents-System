from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.model.database import Base
from dotenv import load_dotenv
import os

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def create_database():
    """Create all tables in the database"""
    Base.metadata.create_all(engine)
    print(f"✅ Database created successfully at {DATABASE_URL}")
    print(f"✅ Tables created: {list(Base.metadata.tables.keys())}")

def recreate_database():
    """Drop and recreate all tables (use when schema changes)"""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    print(f"✅ Database recreated successfully at {DATABASE_URL}")
    print(f"✅ Tables recreated: {list(Base.metadata.tables.keys())}")

def get_db():
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_tree_service():
    """Get TreeDBService with session"""
    from app.services.project_db_service import TreeDBService
    return TreeDBService(SessionLocal())