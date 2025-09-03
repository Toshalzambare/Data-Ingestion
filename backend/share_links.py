"""
Share Links Management System
Handles creation and management of shareable chat links with expiration
"""

from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from models import ShareLink, ChatSession, ChatMessage, ChatCitation, User, ShareAccessLog, ShareComment
import secrets
import json
from fastapi import HTTPException


class ShareLinkService:
    """Service class for managing share links"""
    
    @staticmethod
    def generate_share_token() -> str:
        """Generate a unique share token"""
        return secrets.token_urlsafe(32)
    
    @staticmethod
    def create_share_link(
        db: Session,
        user_id: int,
        chat_session_id: int,
        title: str,
        description: Optional[str] = None,
        expires_in_days: Optional[int] = None,
        allow_comments: bool = False,
        require_password: bool = False,
        password_hash: Optional[str] = None,
        max_views: Optional[int] = None,
        allowed_emails: Optional[List[str]] = None
    ) -> ShareLink:
        """Create a new share link for a chat session"""
        
        # Generate unique token
        share_token = ShareLinkService.generate_share_token()
        
        # Calculate expiration
        expires_at = None
        if expires_in_days:
            expires_at = datetime.utcnow() + timedelta(days=expires_in_days)
        
        # Create share link
        share_link = ShareLink(
            user_id=user_id,
            chat_session_id=chat_session_id,
            share_token=share_token,
            title=title,
            description=description,
            expires_at=expires_at,
            allow_comments=allow_comments,
            require_password=require_password,
            password_hash=password_hash,
            max_views=max_views,
            allowed_emails=allowed_emails
        )
        
        db.add(share_link)
        db.commit()
        db.refresh(share_link)
        
        return share_link
    
    @staticmethod
    def get_share_link(db: Session, share_token: str) -> Optional[ShareLink]:
        """Get a share link by token"""
        share_link = db.query(ShareLink).filter(
            ShareLink.share_token == share_token,
            ShareLink.is_active == True
        ).first()
        
        if share_link:
            # Check expiration
            if share_link.expires_at and share_link.expires_at < datetime.utcnow():
                share_link.is_active = False
                db.commit()
                return None
            
            # Check view limit
            if share_link.max_views and share_link.current_views >= share_link.max_views:
                share_link.is_active = False
                db.commit()
                return None
        
        return share_link
    
    @staticmethod
    def verify_share_access(
        share_link: ShareLink,
        viewer_email: Optional[str] = None,
        password: Optional[str] = None
    ) -> bool:
        """Verify if viewer has access to the shared link"""
        
        # Check if link is active
        if not share_link.is_active:
            return False
        
        # Check email restriction
        if share_link.allowed_emails and viewer_email:
            if viewer_email not in share_link.allowed_emails:
                return False
        
        # Check password (you'll need to implement password verification)
        if share_link.require_password and not password:
            return False
        
        return True
    
    @staticmethod
    def record_access(
        db: Session,
        share_link: ShareLink,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        referrer: Optional[str] = None,
        viewer_email: Optional[str] = None
    ) -> ShareAccessLog:
        """Record access to a shared link"""
        
        # Create access log
        access_log = ShareAccessLog(
            share_link_id=share_link.id,
            ip_address=ip_address,
            user_agent=user_agent,
            referrer=referrer,
            viewer_email=viewer_email
        )
        
        # Update share link stats
        share_link.current_views += 1
        share_link.last_accessed = datetime.utcnow()
        
        db.add(access_log)
        db.commit()
        db.refresh(access_log)
        
        return access_log
    
    @staticmethod
    def get_shared_content(
        db: Session,
        share_link: ShareLink
    ) -> Dict[str, Any]:
        """Get the content of a shared chat session"""
        
        # Get chat session
        session = db.query(ChatSession).filter(
            ChatSession.id == share_link.chat_session_id
        ).first()
        
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found")
        
        # Get messages
        messages = db.query(ChatMessage).filter(
            ChatMessage.session_id == session.id
        ).order_by(ChatMessage.timestamp).all()
        
        # Get citations
        message_ids = [msg.id for msg in messages]
        citations = db.query(ChatCitation).filter(
            ChatCitation.message_id.in_(message_ids)
        ).all()
        
        # Format response
        formatted_messages = []
        for msg in messages:
            msg_citations = [c for c in citations if c.message_id == msg.id]
            formatted_messages.append({
                "id": msg.id,
                "content": msg.content,
                "sender": msg.sender,
                "timestamp": msg.timestamp.isoformat() if msg.timestamp else None,
                "message_type": msg.message_type,
                "citations": [
                    {
                        "id": c.id,
                        "file_name": c.file_name,
                        "chunk_content": c.chunk_content,
                        "source_url": c.source_url
                    } for c in msg_citations
                ]
            })
        
        return {
            "session": {
                "id": session.id,
                "title": session.title,
                "created_at": session.created_at.isoformat() if session.created_at else None,
                "mode": session.mode
            },
            "messages": formatted_messages,
            "share_info": {
                "title": share_link.title,
                "description": share_link.description,
                "created_at": share_link.created_at.isoformat() if share_link.created_at else None,
                "allow_comments": share_link.allow_comments
            }
        }
    
    @staticmethod
    def deactivate_share_link(db: Session, share_link_id: int) -> bool:
        """Deactivate a share link"""
        share_link = db.query(ShareLink).filter(
            ShareLink.id == share_link_id
        ).first()
        
        if share_link:
            share_link.is_active = False
            db.commit()
            return True
        
        return False
    
    @staticmethod
    def get_user_share_links(
        db: Session,
        user_id: int,
        active_only: bool = True
    ) -> List[ShareLink]:
        """Get all share links created by a user"""
        query = db.query(ShareLink).filter(ShareLink.user_id == user_id)
        
        if active_only:
            query = query.filter(ShareLink.is_active == True)
        
        return query.order_by(ShareLink.created_at.desc()).all()
    
    @staticmethod
    def add_comment(
        db: Session,
        share_link_id: int,
        author_name: str,
        content: str,
        author_email: Optional[str] = None
    ) -> ShareComment:
        """Add a comment to a shared chat"""
        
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
    def get_comments(db: Session, share_link_id: int) -> List[ShareComment]:
        """Get all comments for a shared chat"""
        return db.query(ShareComment).filter(
            ShareComment.share_link_id == share_link_id,
            ShareComment.is_approved == True
        ).order_by(ShareComment.created_at).all()