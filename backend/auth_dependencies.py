"""
Authentication Dependencies Module
Provides dependency injection functions for service-specific authentication
"""

from typing import Dict, Optional
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from database import get_db
from auth_service import AuthService
from connector_service import ConnectorService
from models import User, Connector


def get_current_user_dependency(request: Request, db: Session = Depends(get_db)) -> User:
    """
    Get the current authenticated user from JWT token.
    This is the base authentication that all protected endpoints should use.
    """
    return AuthService.get_current_user(request, db)


def get_gmail_credentials(
    request: Request,
    db: Session = Depends(get_db)
) -> Dict[str, any]:
    """
    Get Gmail credentials for the current user.
    Checks that the user has connected their Gmail account.
    """
    user = AuthService.get_current_user(request, db)
    
    try:
        tokens = ConnectorService.get_connector_tokens(db, user.id, 'gmail')
        return {
            'email': user.email,
            'user_id': user.id,
            'access_token': tokens['access_token'],
            'refresh_token': tokens['refresh_token'],
            'service_email': tokens['service_email']
        }
    except HTTPException as e:
        if e.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Gmail not connected. Please connect your Gmail account in your profile settings."
            )
        raise


def get_google_drive_credentials(
    request: Request,
    db: Session = Depends(get_db)
) -> Dict[str, any]:
    """
    Get Google Drive credentials for the current user.
    Checks that the user has connected their Google Drive account.
    """
    user = AuthService.get_current_user(request, db)
    
    try:
        tokens = ConnectorService.get_connector_tokens(db, user.id, 'google_drive')
        return {
            'email': user.email,
            'user_id': user.id,
            'access_token': tokens['access_token'],
            'refresh_token': tokens['refresh_token'],
            'service_email': tokens['service_email']
        }
    except HTTPException as e:
        if e.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Google Drive not connected. Please connect your Google Drive account in your profile settings."
            )
        raise


def get_google_calendar_credentials(
    request: Request,
    db: Session = Depends(get_db)
) -> Dict[str, any]:
    """
    Get Google Calendar credentials for the current user.
    Checks that the user has connected their Google Calendar account.
    """
    user = AuthService.get_current_user(request, db)
    
    try:
        tokens = ConnectorService.get_connector_tokens(db, user.id, 'google_calendar')
        return {
            'email': user.email,
            'user_id': user.id,
            'access_token': tokens['access_token'],
            'refresh_token': tokens['refresh_token'],
            'service_email': tokens['service_email']
        }
    except HTTPException as e:
        if e.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Google Calendar not connected. Please connect your Google Calendar account in your profile settings."
            )
        raise


def get_google_photos_credentials(
    request: Request,
    db: Session = Depends(get_db)
) -> Dict[str, any]:
    """
    Get Google Photos credentials for the current user.
    Checks that the user has connected their Google Photos account.
    """
    user = AuthService.get_current_user(request, db)
    
    try:
        tokens = ConnectorService.get_connector_tokens(db, user.id, 'google_photos')
        return {
            'email': user.email,
            'user_id': user.id,
            'access_token': tokens['access_token'],
            'refresh_token': tokens['refresh_token'],
            'service_email': tokens['service_email']
        }
    except HTTPException as e:
        if e.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Google Photos not connected. Please connect your Google Photos account in your profile settings."
            )
        raise


def get_onedrive_credentials(
    request: Request,
    db: Session = Depends(get_db)
) -> Dict[str, any]:
    """
    Get OneDrive credentials for the current user.
    Checks that the user has connected their OneDrive account.
    """
    user = AuthService.get_current_user(request, db)
    
    try:
        tokens = ConnectorService.get_connector_tokens(db, user.id, 'onedrive')
        return {
            'email': user.email,
            'user_id': user.id,
            'access_token': tokens['access_token'],
            'refresh_token': tokens['refresh_token'],
            'service_email': tokens['service_email']
        }
    except HTTPException as e:
        if e.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="OneDrive not connected. Please connect your OneDrive account in your profile settings."
            )
        raise


def get_service_credentials(
    service_name: str,
    request: Request,
    db: Session = Depends(get_db)
) -> Dict[str, any]:
    """
    Generic function to get credentials for any supported service.
    
    Args:
        service_name: Name of the service ('gmail', 'google_drive', 'google_calendar', 'google_photos', 'onedrive')
        request: FastAPI request object
        db: Database session
        
    Returns:
        Dictionary containing user info and service tokens
    """
    service_map = {
        'gmail': get_gmail_credentials,
        'google_drive': get_google_drive_credentials,
        'google_calendar': get_google_calendar_credentials,
        'google_photos': get_google_photos_credentials,
        'onedrive': get_onedrive_credentials
    }
    
    if service_name not in service_map:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported service: {service_name}"
        )
    
    return service_map[service_name](request, db)


def optional_service_credentials(
    service_name: str,
    request: Request,
    db: Session = Depends(get_db)
) -> Optional[Dict[str, any]]:
    """
    Try to get service credentials, but return None if not connected.
    Useful for endpoints that can work with or without service connection.
    """
    try:
        return get_service_credentials(service_name, request, db)
    except HTTPException as e:
        if e.status_code == 403:  # Service not connected
            return None
        raise