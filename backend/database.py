"""
Database Configuration Module

Provides SQLAlchemy engine and session management using centralized config.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base

from config import settings


# The engine is the main entry point for SQLAlchemy
# Configure connection pooling for high concurrency (Celery workers)
engine = create_engine(
    settings.database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=True,  # Test connections before using them
    echo_pool=settings.debug,  # Enable pool logging in debug mode
    echo=settings.debug,  # Enable SQL logging in debug mode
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