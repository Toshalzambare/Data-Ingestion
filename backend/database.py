import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base
from dotenv import load_dotenv

load_dotenv()

# --- PostgreSQL Connection Settings for Localhost ---
POSTGRES_USER = os.getenv("POSTGRES_USER")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")
POSTGRES_DB = os.getenv("POSTGRES_DB")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")

# DATABASE_URL = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:5432/{POSTGRES_DB}?sslmode=disable"
DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:5432/data_ingestion"

# The engine is the main entry point for SQLAlchemy
# Configure connection pooling for high concurrency (100 Celery workers)
engine = create_engine(
    DATABASE_URL,
    pool_size=50,  # Number of connections to maintain in pool
    max_overflow=100,  # Maximum overflow connections above pool_size
    pool_timeout=30,  # Timeout in seconds before giving up on getting a connection
    pool_recycle=3600,  # Recycle connections after 1 hour
    pool_pre_ping=True,  # Test connections before using them
    echo_pool=False  # Set to True for debugging connection pool issues
)

# A session is the main handle for database conversations
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for our models to inherit from
Base = declarative_base()

def create_db_and_tables():
    """
    Creates the database file and all tables defined in the models.
    """
    from models import Base # Import Base from our models file
    Base.metadata.create_all(bind=engine)

def get_db():
    """
    Dependency to get database session
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()