from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base

# Define the location of the SQLite database file
DATABASE_URL = "sqlite:///./knowledge_hub.db"

# The engine is the main entry point for SQLAlchemy
engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 15}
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