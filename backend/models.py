from sqlalchemy import Column, Integer, String, LargeBinary, Boolean, DateTime
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
from sqlalchemy.sql import func

Base = declarative_base()

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String)
    
    # We store the refresh_token in an encrypted format (LargeBinary for bytes)
    encrypted_refresh_token = Column(LargeBinary, nullable=True)
    google_drive_change_token = Column(String, nullable=True)
    is_initial_sync_complete = Column(Boolean, default=False)

    google_channel_id = Column(String, nullable=True, index=True)
    sync_status = Column(String, default='idle', nullable=False)


class IngestionRule(Base):
    __tablename__ = "ingestion_rules"

    id = Column(Integer, primary_key=True, index=True)
    user_email = Column(String, index=True, nullable=False)
    rule_type = Column(String, nullable=False)  # e.g., 'folder_exclude', 'filetype_exclude'
    value = Column(String, nullable=False)      # e.g., 'Archived Projects' or '.zip'


class SyncedFile(Base):
    """The master list of all file IDs a user has chosen to sync."""
    __tablename__ = "synced_files"

    id = Column(Integer, primary_key=True, index=True)
    user_email = Column(String, index=True, nullable=False)
    file_id = Column(String, index=True, nullable=False)
    file_name = Column(String, nullable=False)


class PendingUpdate(Base):
    """A staging area for detected Drive changes awaiting user approval."""
    __tablename__ = "pending_updates"

    id = Column(Integer, primary_key=True, index=True)
    user_email = Column(String, index=True, nullable=False)
    file_id = Column(String, index=True, nullable=False)
    file_name = Column(String, nullable=False)
    change_type = Column(String, nullable=False) # Will be 'added', 'modified', or 'deleted'
    timestamp = Column(DateTime, server_default=func.now(), nullable=False)