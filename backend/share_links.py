"""
Share Links Management System
Handles creation and management of shareable chat links with expiration
"""

from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from sqlalchemy import Column, String, Integer, DateTime, Boolean, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship, Session
from database import Base
import secrets
import json
from fastapi import HTTPException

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
    created_at = Column(DateTime, default=datetime.utcnow)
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
    accessed_at = Column(DateTime, default=datetime.utcnow)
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
    created_at = Column(DateTime, default=datetime.utcnow)
    is_approved = Column(Boolean, default=True)
    
    # Relationships
    share_link = relationship("ShareLink", back_populates="comments")


class ShareLinkService:
    """Service for managing shareable chat links"""
    
    @staticmethod
    def create_share_link(
        db: Session,
        user_id: int,
        chat_session_id: int,
        title: str,
        description: Optional[str] = None,
        expires_in_hours: Optional[int] = 168,  # Default 7 days
        max_views: Optional[int] = None,
        allow_comments: bool = False,
        require_password: bool = False,
        password: Optional[str] = None,
        allowed_emails: Optional[List[str]] = None
    ) -> ShareLink:
        """Create a new shareable link for a chat session"""
        
        # Generate unique token
        share_token = secrets.token_urlsafe(32)
        
        # Calculate expiration
        expires_at = None
        if expires_in_hours:
            expires_at = datetime.utcnow() + timedelta(hours=expires_in_hours)
        
        # Hash password if provided
        password_hash = None
        if require_password and password:
            from security import get_password_hash
            password_hash = get_password_hash(password)
        
        # Create share link
        share_link = ShareLink(
            user_id=user_id,
            chat_session_id=chat_session_id,
            share_token=share_token,
            title=title,
            description=description,
            expires_at=expires_at,
            max_views=max_views,
            allow_comments=allow_comments,
            require_password=require_password,
            password_hash=password_hash,
            allowed_emails=allowed_emails
        )
        
        db.add(share_link)
        db.commit()
        db.refresh(share_link)
        
        return share_link
    
    @staticmethod
    def get_share_link(
        db: Session,
        share_token: str,
        password: Optional[str] = None,
        viewer_email: Optional[str] = None
    ) -> Optional[Dict[Any, Any]]:
        """Retrieve a share link if valid and accessible"""
        
        # Find share link
        share_link = db.query(ShareLink).filter(
            ShareLink.share_token == share_token
        ).first()
        
        if not share_link:
            raise HTTPException(status_code=404, detail="Share link not found")
        
        # Check if active
        if not share_link.is_active:
            raise HTTPException(status_code=403, detail="Share link is no longer active")
        
        # Check expiration
        if share_link.expires_at and datetime.utcnow() > share_link.expires_at:
            share_link.is_active = False
            db.commit()
            raise HTTPException(status_code=403, detail="Share link has expired")
        
        # Check view limit
        if share_link.max_views and share_link.current_views >= share_link.max_views:
            share_link.is_active = False
            db.commit()
            raise HTTPException(status_code=403, detail="Share link has reached maximum views")
        
        # Check password
        if share_link.require_password:
            if not password:
                raise HTTPException(status_code=401, detail="Password required")
            from security import verify_password
            if not verify_password(password, share_link.password_hash):
                raise HTTPException(status_code=401, detail="Invalid password")
        
        # Check allowed emails
        if share_link.allowed_emails:
            if not viewer_email or viewer_email not in share_link.allowed_emails:
                raise HTTPException(status_code=403, detail="Access restricted to specific users")
        
        # Update access count and timestamp
        share_link.current_views += 1
        share_link.last_accessed = datetime.utcnow()
        db.commit()
        
        # Return share data with chat session
        return {
            "id": share_link.id,
            "title": share_link.title,
            "description": share_link.description,
            "chat_session": share_link.chat_session,
            "allow_comments": share_link.allow_comments,
            "created_at": share_link.created_at.isoformat(),
            "expires_at": share_link.expires_at.isoformat() if share_link.expires_at else None,
            "views_remaining": (share_link.max_views - share_link.current_views) if share_link.max_views else None
        }
    
    @staticmethod
    def log_access(
        db: Session,
        share_link_id: int,
        ip_address: str,
        user_agent: str,
        referrer: Optional[str] = None,
        viewer_email: Optional[str] = None
    ):
        """Log access to a shared link"""
        
        access_log = ShareAccessLog(
            share_link_id=share_link_id,
            ip_address=ip_address,
            user_agent=user_agent,
            referrer=referrer,
            viewer_email=viewer_email
        )
        
        db.add(access_log)
        db.commit()
    
    @staticmethod
    def add_comment(
        db: Session,
        share_link_id: int,
        author_name: str,
        content: str,
        author_email: Optional[str] = None
    ) -> ShareComment:
        """Add a comment to a shared chat"""
        
        # Verify share link exists and allows comments
        share_link = db.query(ShareLink).filter(ShareLink.id == share_link_id).first()
        if not share_link:
            raise HTTPException(status_code=404, detail="Share link not found")
        
        if not share_link.allow_comments:
            raise HTTPException(status_code=403, detail="Comments are not allowed on this share")
        
        comment = ShareComment(
            share_link_id=share_link_id,
            author_name=author_name,
            author_email=author_email,
            content=content
        )
        
        db.add(comment)
        db.commit()
        db.refresh(comment)
        
        return comment
    
    @staticmethod
    def get_user_share_links(
        db: Session,
        user_id: int,
        include_expired: bool = False
    ) -> List[ShareLink]:
        """Get all share links created by a user"""
        
        query = db.query(ShareLink).filter(ShareLink.user_id == user_id)
        
        if not include_expired:
            query = query.filter(ShareLink.is_active == True)
        
        return query.order_by(ShareLink.created_at.desc()).all()
    
    @staticmethod
    def revoke_share_link(
        db: Session,
        user_id: int,
        share_link_id: int
    ) -> bool:
        """Revoke a share link"""
        
        share_link = db.query(ShareLink).filter(
            ShareLink.id == share_link_id,
            ShareLink.user_id == user_id
        ).first()
        
        if not share_link:
            return False
        
        share_link.is_active = False
        db.commit()
        
        return True
    
    @staticmethod
    def get_share_analytics(
        db: Session,
        user_id: int,
        share_link_id: int
    ) -> Dict[str, Any]:
        """Get analytics for a share link"""
        
        share_link = db.query(ShareLink).filter(
            ShareLink.id == share_link_id,
            ShareLink.user_id == user_id
        ).first()
        
        if not share_link:
            raise HTTPException(status_code=404, detail="Share link not found")
        
        # Get access logs
        access_logs = db.query(ShareAccessLog).filter(
            ShareAccessLog.share_link_id == share_link_id
        ).order_by(ShareAccessLog.accessed_at.desc()).limit(100).all()
        
        # Get comments
        comments = db.query(ShareComment).filter(
            ShareComment.share_link_id == share_link_id
        ).order_by(ShareComment.created_at.desc()).all()
        
        # Calculate analytics
        unique_ips = set(log.ip_address for log in access_logs)
        
        return {
            "share_link": {
                "id": share_link.id,
                "title": share_link.title,
                "created_at": share_link.created_at.isoformat(),
                "expires_at": share_link.expires_at.isoformat() if share_link.expires_at else None,
                "is_active": share_link.is_active,
                "total_views": share_link.current_views,
                "max_views": share_link.max_views,
                "allow_comments": share_link.allow_comments
            },
            "analytics": {
                "unique_visitors": len(unique_ips),
                "total_accesses": len(access_logs),
                "last_accessed": share_link.last_accessed.isoformat() if share_link.last_accessed else None,
                "comment_count": len(comments)
            },
            "recent_accesses": [
                {
                    "accessed_at": log.accessed_at.isoformat(),
                    "ip_address": log.ip_address[:6] + "***",  # Partially hide IP
                    "referrer": log.referrer
                }
                for log in access_logs[:10]
            ],
            "comments": [
                {
                    "id": comment.id,
                    "author_name": comment.author_name,
                    "content": comment.content,
                    "created_at": comment.created_at.isoformat()
                }
                for comment in comments
            ]
        }