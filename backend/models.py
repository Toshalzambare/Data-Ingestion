from sqlalchemy import Column, Integer, String, LargeBinary, Boolean, DateTime, Text, ForeignKey, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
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
    
    # Relationship to share links
    share_links = relationship("ShareLink", back_populates="user", cascade="all, delete-orphan")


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


class ChatSession(Base):
    """Chat sessions to organize conversation history."""
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_email = Column(String, index=True, nullable=False)
    title = Column(String, nullable=False, default="New Conversation")
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
    mode = Column(String, default="general", nullable=False)  # 'general' or 'research'
    is_pinned = Column(Boolean, default=False, nullable=False)
    tags = Column(JSON, nullable=True)  # Store tags as JSON array
    search_results = Column(JSON, nullable=True)  # Store search results for research mode
    
    # Deprecated fields (kept for backward compatibility during migration)
    is_focus_mode = Column(Boolean, default=False, nullable=False)
    focus_files = Column(JSON, nullable=True)
    
    # Relationships
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.timestamp")
    share_links = relationship("ShareLink", back_populates="chat_session", cascade="all, delete-orphan")
    focus_sessions = relationship("FocusSession", back_populates="chat_session", cascade="all, delete-orphan")


class ChatMessage(Base):
    """Individual messages within chat sessions."""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    focus_session_id = Column(Integer, ForeignKey("focus_sessions.id", ondelete="SET NULL"), index=True, nullable=True)
    content = Column(Text, nullable=False)
    sender = Column(String, nullable=False)  # 'user' or 'assistant'
    timestamp = Column(DateTime, server_default=func.now(), nullable=False)
    message_type = Column(String, default="text", nullable=False)  # 'text', 'query', 'response', 'file_search'
    
    # Relationships
    session = relationship("ChatSession", back_populates="messages")
    focus_session = relationship("FocusSession", back_populates="messages")
    citations = relationship("ChatCitation", back_populates="message", cascade="all, delete-orphan")


class ChatCitation(Base):
    """Citations/sources linked to chat messages."""
    __tablename__ = "chat_citations"

    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("chat_messages.id", ondelete="CASCADE"), index=True, nullable=False)
    file_name = Column(String, nullable=False)
    source_url = Column(String, nullable=True)  # Optional URL for web sources
    chunk_content = Column(Text, nullable=True)  # Preview of the source content
    file_id = Column(String, nullable=True)  # Google Drive file ID or other identifier
    highlight_start = Column(Integer, nullable=True)  # Character position for highlighting
    highlight_end = Column(Integer, nullable=True)  # Character position for highlighting
    
    # Relationship
    message = relationship("ChatMessage", back_populates="citations")


class FocusSession(Base):
    """Focus sessions within research mode chats."""
    __tablename__ = "focus_sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    chat_session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    name = Column(String, nullable=False)
    focus_files = Column(JSON, nullable=False)  # Array of {file_id, file_name, file_type} objects
    state = Column(String, default="active", nullable=False)  # 'active', 'closed'
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    closed_at = Column(DateTime, nullable=True)
    
    # Relationships
    chat_session = relationship("ChatSession", back_populates="focus_sessions")
    messages = relationship("ChatMessage", back_populates="focus_session")


class SharedChat(Base):
    """Shared chat sessions that can be accessed via public links."""
    __tablename__ = "shared_chats"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    share_token = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=True)  # For password protection
    expires_at = Column(DateTime, nullable=True)  # Null means never expires
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    allow_download = Column(Boolean, default=False, nullable=False)
    include_files = Column(Boolean, default=True, nullable=False)
    include_images = Column(Boolean, default=True, nullable=False)
    
    # Relationship
    session = relationship("ChatSession")


class FocusTemplate(Base):
    """Saved focus mode templates with file lists."""
    __tablename__ = "focus_templates"

    id = Column(Integer, primary_key=True, index=True)
    user_email = Column(String, index=True, nullable=False)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    files = Column(JSON, nullable=False)  # Store file info as JSON array
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
    usage_count = Column(Integer, default=0, nullable=False)
    last_used = Column(DateTime, nullable=True)


class ShareLink(Base):
    """Database model for shareable chat links"""
    __tablename__ = "share_links"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    chat_session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False)
    share_token = Column(String, unique=True, index=True, nullable=False)
    
    # Share settings
    title = Column(String, nullable=False)
    description = Column(Text)
    is_active = Column(Boolean, default=True)
    allow_comments = Column(Boolean, default=False)
    require_password = Column(Boolean, default=False)
    password_hash = Column(String, nullable=True)
    
    # Access control
    max_views = Column(Integer, nullable=True)  # None = unlimited
    current_views = Column(Integer, default=0)
    allowed_emails = Column(JSON, nullable=True)  # List of allowed email addresses
    
    # Timestamps
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    expires_at = Column(DateTime, nullable=True)
    last_accessed = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="share_links")
    chat_session = relationship("ChatSession", back_populates="share_links")
    access_logs = relationship("ShareAccessLog", back_populates="share_link", cascade="all, delete-orphan")
    comments = relationship("ShareComment", back_populates="share_link", cascade="all, delete-orphan")


class ShareAccessLog(Base):
    """Tracks access to shared links"""
    __tablename__ = "share_access_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    share_link_id = Column(Integer, ForeignKey("share_links.id"), nullable=False)
    
    # Access details
    accessed_at = Column(DateTime, server_default=func.now(), nullable=False)
    ip_address = Column(String)
    user_agent = Column(String)
    referrer = Column(String)
    viewer_email = Column(String, nullable=True)
    
    # Relationships
    share_link = relationship("ShareLink", back_populates="access_logs")


class ShareComment(Base):
    """Comments on shared chats"""
    __tablename__ = "share_comments"
    
    id = Column(Integer, primary_key=True, index=True)
    share_link_id = Column(Integer, ForeignKey("share_links.id"), nullable=False)
    
    # Comment details
    author_name = Column(String, nullable=False)
    author_email = Column(String, nullable=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    is_approved = Column(Boolean, default=True)
    
    # Relationships
    share_link = relationship("ShareLink", back_populates="comments")