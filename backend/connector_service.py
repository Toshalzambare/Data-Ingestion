"""
Connector Service Module
Manages OAuth connections to external services (Google Drive, Gmail, OneDrive, etc.)
Each connector stores tokens separately from user authentication
"""

import os
import json
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from google_auth_oauthlib.flow import Flow
import requests
from pydantic import BaseModel

from models import User, Connector
from security import encrypt_token, decrypt_token
from database import SessionLocal
from dotenv import load_dotenv

load_dotenv()

# Configuration
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
# Use a different env variable for connectors to avoid conflict with auth redirect URI
CONNECTOR_REDIRECT_URI = os.getenv("CONNECTOR_REDIRECT_URI", "http://localhost:8000/auth/connectors/callback")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")

# Service-specific OAuth scopes
GOOGLE_DRIVE_SCOPES = [
    'https://www.googleapis.com/auth/drive.readonly'
]

GMAIL_SCOPES = [
    'https://www.googleapis.com/auth/gmail.readonly'
]

GOOGLE_CALENDAR_SCOPES = [
    'https://www.googleapis.com/auth/calendar.readonly'
]

GOOGLE_PHOTOS_SCOPES = [
    'https://www.googleapis.com/auth/photoslibrary.readonly'
]

MICROSOFT_ONEDRIVE_SCOPES = [
    'Files.Read.All',
    'User.Read',
    'offline_access'
]

# Google client configuration
GOOGLE_CLIENT_CONFIG = {
    "web": {
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": [CONNECTOR_REDIRECT_URI],
    }
}

# Microsoft configuration
MICROSOFT_CLIENT_ID = os.getenv("MICROSOFT_CLIENT_ID", "")
MICROSOFT_CLIENT_SECRET = os.getenv("MICROSOFT_CLIENT_SECRET", "")
MICROSOFT_TENANT_ID = os.getenv("MICROSOFT_TENANT_ID", "common")
MICROSOFT_REDIRECT_URI = os.getenv("MICROSOFT_REDIRECT_URI", "http://localhost:8000/auth/microsoft/callback")


# Pydantic models
class ConnectorStatus(BaseModel):
    service_name: str
    is_connected: bool
    service_email: Optional[str]
    connected_at: Optional[datetime]
    last_synced: Optional[datetime]
    sync_status: Optional[str]
    scopes: Optional[List[str]]


class ConnectRequest(BaseModel):
    service_name: str
    return_url: Optional[str] = None


class DisconnectRequest(BaseModel):
    service_name: str


class ConnectorService:
    """Service class for managing OAuth connectors"""
    
    # Service configurations
    SERVICE_CONFIGS = {
        'google_drive': {
            'scopes': GOOGLE_DRIVE_SCOPES,
            'name': 'Google Drive',
            'description': 'Access and sync files from Google Drive',
            'icon': 'google-drive'
        },
        'gmail': {
            'scopes': GMAIL_SCOPES,
            'name': 'Gmail',
            'description': 'Access and sync emails from Gmail',
            'icon': 'gmail'
        },
        'google_calendar': {
            'scopes': GOOGLE_CALENDAR_SCOPES,
            'name': 'Google Calendar',
            'description': 'Access calendar events',
            'icon': 'calendar'
        },
        'google_photos': {
            'scopes': GOOGLE_PHOTOS_SCOPES,
            'name': 'Google Photos',
            'description': 'Access photos and albums',
            'icon': 'photos'
        },
        'onedrive': {
            'scopes': MICROSOFT_ONEDRIVE_SCOPES,
            'name': 'Microsoft OneDrive',
            'description': 'Access and sync files from OneDrive',
            'icon': 'onedrive'
        }
    }
    
    @staticmethod
    def get_available_connectors() -> List[Dict[str, Any]]:
        """Get list of all available connectors with their configurations"""
        return [
            {
                'service_name': key,
                **value
            }
            for key, value in ConnectorService.SERVICE_CONFIGS.items()
        ]
    
    @staticmethod
    def get_user_connectors(db: Session, user_id: int) -> List[ConnectorStatus]:
        """Get all connectors for a user"""
        connectors = db.query(Connector).filter(
            Connector.user_id == user_id
        ).all()
        
        result = []
        for service_name in ConnectorService.SERVICE_CONFIGS.keys():
            connector = next((c for c in connectors if c.service_name == service_name), None)
            
            if connector:
                result.append(ConnectorStatus(
                    service_name=service_name,
                    is_connected=connector.is_active,
                    service_email=connector.service_email,
                    connected_at=connector.connected_at,
                    last_synced=connector.last_synced,
                    sync_status=connector.sync_status,
                    scopes=connector.scopes
                ))
            else:
                result.append(ConnectorStatus(
                    service_name=service_name,
                    is_connected=False,
                    service_email=None,
                    connected_at=None,
                    last_synced=None,
                    sync_status=None,
                    scopes=None
                ))
        
        return result
    
    @staticmethod
    def get_connector_status(db: Session, user_id: int) -> Dict[str, List[str]]:
        """Get simplified connector status for permission gating"""
        active_connectors = db.query(Connector).filter(
            Connector.user_id == user_id,
            Connector.is_active == True
        ).all()
        
        return {
            "connected_services": [c.service_name for c in active_connectors]
        }
    
    @staticmethod
    def initiate_google_connector(service_name: str, user_id: int, return_url: Optional[str] = None) -> str:
        """Initiate Google OAuth flow for a specific service"""
        if service_name not in ['google_drive', 'gmail', 'google_calendar', 'google_photos']:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Google service name"
            )
        
        config = ConnectorService.SERVICE_CONFIGS[service_name]
        scopes = config['scopes']
        
        # Store state for callback
        state_data = {
            'user_id': user_id,
            'service_name': service_name,
            'return_url': return_url or f"{FRONTEND_URL}/profile/connectors"
        }
        
        # Create OAuth flow
        flow = Flow.from_client_config(
            client_config=GOOGLE_CLIENT_CONFIG,
            scopes=scopes,
            redirect_uri=f"{CONNECTOR_REDIRECT_URI}/{service_name}"
        )
        
        # Generate authorization URL with state
        auth_url, state = flow.authorization_url(
            access_type='offline',
            prompt='consent',
            state=json.dumps(state_data)  # Pass state as proper JSON string
        )
        
        return auth_url
    
    @staticmethod
    def handle_google_callback(db: Session, service_name: str, code: str, state: Dict) -> Connector:
        """Handle Google OAuth callback and store tokens"""
        if service_name not in ['google_drive', 'gmail', 'google_calendar', 'google_photos']:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Google service name"
            )
        
        config = ConnectorService.SERVICE_CONFIGS[service_name]
        scopes = config['scopes']
        user_id = state.get('user_id')
        
        # Create OAuth flow
        flow = Flow.from_client_config(
            client_config=GOOGLE_CLIENT_CONFIG,
            scopes=scopes,
            redirect_uri=f"{CONNECTOR_REDIRECT_URI}/{service_name}"
        )
        
        # Exchange code for tokens
        flow.fetch_token(code=code)
        credentials = flow.credentials
        
        # Get user info using the access token
        userinfo_response = requests.get(
            'https://www.googleapis.com/oauth2/v1/userinfo',
            headers={'Authorization': f'Bearer {credentials.token}'}
        )
        user_info = userinfo_response.json()
        service_email = user_info.get("email")
        
        # Check if connector already exists
        connector = db.query(Connector).filter(
            Connector.user_id == user_id,
            Connector.service_name == service_name
        ).first()
        
        if connector:
            # Update existing connector
            connector.encrypted_access_token = encrypt_token(credentials.token) if credentials.token else None
            connector.encrypted_refresh_token = encrypt_token(credentials.refresh_token)
            connector.token_expiry = credentials.expiry
            connector.service_email = service_email
            connector.scopes = scopes
            connector.is_active = True
            connector.connected_at = datetime.now(timezone.utc)
            connector.sync_status = 'idle'
            connector.error_message = None
        else:
            # Create new connector
            connector = Connector(
                user_id=user_id,
                service_name=service_name,
                service_email=service_email,
                encrypted_access_token=encrypt_token(credentials.token) if credentials.token else None,
                encrypted_refresh_token=encrypt_token(credentials.refresh_token),
                token_expiry=credentials.expiry,
                scopes=scopes,
                is_active=True,
                sync_status='idle'
            )
            db.add(connector)
        
        # Store additional metadata
        connector.service_metadata = {
            'user_name': user_info.get('name'),
            'user_picture': user_info.get('picture')
        }
        
        db.commit()
        db.refresh(connector)
        
        return connector
    
    @staticmethod
    def initiate_microsoft_connector(service_name: str, user_id: int, return_url: Optional[str] = None) -> str:
        """Initiate Microsoft OAuth flow for OneDrive (without PKCE for desktop app)"""
        from urllib.parse import urlencode
        
        if service_name != 'onedrive':
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Microsoft service name"
            )
        
        if not MICROSOFT_CLIENT_ID:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="Microsoft OAuth not configured"
            )
        
        # Simple state without PKCE
        state_data = {
            'user_id': user_id,
            'service_name': service_name,
            'return_url': return_url or f"{FRONTEND_URL}/profile/connectors"
        }
        
        # Build authorization URL
        auth_base_url = f"https://login.microsoftonline.com/{MICROSOFT_TENANT_ID}/oauth2/v2.0/authorize"
        
        params = {
            'client_id': MICROSOFT_CLIENT_ID,
            'response_type': 'code',
            'redirect_uri': MICROSOFT_REDIRECT_URI,
            'response_mode': 'query',
            'scope': ' '.join(MICROSOFT_ONEDRIVE_SCOPES),
            'state': json.dumps(state_data)
            # No PKCE parameters
        }
        
        # Build URL with proper encoding
        auth_url = auth_base_url + '?' + urlencode(params)
        
        return auth_url
    
    @staticmethod
    def handle_microsoft_callback(db: Session, code: str, state: Dict) -> Connector:
        """Handle Microsoft OAuth callback and store tokens (standard flow without PKCE)"""
        print(f"\n=== MICROSOFT CALLBACK START ===")
        print(f"State data: {state}")
        
        user_id = state.get('user_id')
        service_name = 'onedrive'
        
        print(f"User ID: {user_id}")
        
        # Exchange code for tokens
        token_url = f"https://login.microsoftonline.com/{MICROSOFT_TENANT_ID}/oauth2/v2.0/token"
        
        # Public client flow - NO client_secret for Mobile/Desktop apps
        token_data = {
            'client_id': MICROSOFT_CLIENT_ID,
            # NO client_secret - Azure treats this as a public client
            'code': code,
            'redirect_uri': MICROSOFT_REDIRECT_URI,
            'grant_type': 'authorization_code'
        }
        
        print(f"Exchanging code for tokens...")
        # Try without Origin header and let requests handle the content type
        # Azure Mobile/Desktop apps shouldn't need cross-origin headers
        token_response = requests.post(token_url, data=token_data)
        
        if token_response.status_code != 200:
            print(f"Token exchange failed: {token_response.status_code}")
            print(f"Response: {token_response.text}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to exchange code for tokens: {token_response.text}"
            )
        
        tokens = token_response.json()
        
        # Get user info
        headers = {'Authorization': f'Bearer {tokens["access_token"]}'}
        user_response = requests.get('https://graph.microsoft.com/v1.0/me', headers=headers)
        
        if user_response.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to get user information"
            )
        
        user_info = user_response.json()
        service_email = user_info.get('userPrincipalName') or user_info.get('mail')
        
        # Check if connector already exists
        connector = db.query(Connector).filter(
            Connector.user_id == user_id,
            Connector.service_name == service_name
        ).first()
        
        if connector:
            # Update existing connector
            connector.encrypted_access_token = encrypt_token(tokens['access_token'])
            connector.encrypted_refresh_token = encrypt_token(tokens['refresh_token'])
            connector.token_expiry = datetime.now(timezone.utc) + timedelta(seconds=tokens['expires_in'])  # Use datetime instead of timestamp
            connector.service_email = service_email
            connector.scopes = MICROSOFT_ONEDRIVE_SCOPES
            connector.is_active = True
            connector.connected_at = datetime.now(timezone.utc)
            connector.sync_status = 'idle'
            connector.error_message = None
        else:
            # Create new connector
            connector = Connector(
                user_id=user_id,
                service_name=service_name,
                service_email=service_email,
                encrypted_access_token=encrypt_token(tokens['access_token']),
                encrypted_refresh_token=encrypt_token(tokens['refresh_token']),
                token_expiry=datetime.now(timezone.utc) + timedelta(seconds=tokens['expires_in']),  # Use datetime instead of timestamp
                scopes=MICROSOFT_ONEDRIVE_SCOPES,
                is_active=True,
                sync_status='idle'
            )
            db.add(connector)
        
        # Store additional metadata
        connector.metadata = {
            'user_name': user_info.get('displayName'),
            'user_id': user_info.get('id')
        }
        
        db.commit()
        db.refresh(connector)
        
        print(f"[SUCCESS] OneDrive connector saved successfully!")
        print(f"Connector ID: {connector.id}")
        print(f"Service email: {connector.service_email}")
        print(f"=== MICROSOFT CALLBACK END ===\n")
        
        return connector
    
    @staticmethod
    def disconnect_service(db: Session, user_id: int, service_name: str):
        """Disconnect a service by deactivating its connector"""
        connector = db.query(Connector).filter(
            Connector.user_id == user_id,
            Connector.service_name == service_name
        ).first()
        
        if not connector:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Connector for {service_name} not found"
            )
        
        # Deactivate connector (don't delete to preserve history)
        connector.is_active = False
        connector.sync_status = 'disconnected'
        db.commit()
        
        return {"message": f"{service_name} disconnected successfully"}
    
    @staticmethod
    def get_connector_tokens(db: Session, user_id: int, service_name: str) -> Dict[str, str]:
        """Get decrypted tokens for a connector (for internal use)"""
        connector = db.query(Connector).filter(
            Connector.user_id == user_id,
            Connector.service_name == service_name,
            Connector.is_active == True
        ).first()
        
        if not connector:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Active connector for {service_name} not found"
            )
        
        return {
            'access_token': decrypt_token(connector.encrypted_access_token) if connector.encrypted_access_token else None,
            'refresh_token': decrypt_token(connector.encrypted_refresh_token),
            'service_email': connector.service_email
        }
    
    @staticmethod
    def refresh_google_token(db: Session, connector: Connector) -> str:
        """Refresh Google access token using refresh token"""
        refresh_token = decrypt_token(connector.encrypted_refresh_token)
        
        token_data = {
            'client_id': GOOGLE_CLIENT_ID,
            'client_secret': GOOGLE_CLIENT_SECRET,
            'refresh_token': refresh_token,
            'grant_type': 'refresh_token'
        }
        
        response = requests.post('https://oauth2.googleapis.com/token', data=token_data)
        
        if response.status_code != 200:
            connector.sync_status = 'error'
            connector.error_message = 'Failed to refresh token'
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Failed to refresh Google token"
            )
        
        tokens = response.json()
        new_access_token = tokens['access_token']
        
        # Update connector with new token
        connector.encrypted_access_token = encrypt_token(new_access_token)
        connector.token_expiry = datetime.now(timezone.utc) + timedelta(seconds=tokens.get('expires_in', 3600))
        db.commit()
        
        return new_access_token
    
    @staticmethod
    def refresh_microsoft_token(db: Session, connector: Connector) -> str:
        """Refresh Microsoft access token using refresh token"""
        refresh_token = decrypt_token(connector.encrypted_refresh_token)
        
        if not refresh_token or refresh_token == "":
            print(f"ERROR: No refresh token available for connector {connector.id}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No refresh token available. Please reconnect OneDrive."
            )
        
        token_url = f"https://login.microsoftonline.com/{MICROSOFT_TENANT_ID}/oauth2/v2.0/token"
        
        # Public client flow - NO client_secret
        token_data = {
            'client_id': MICROSOFT_CLIENT_ID,
            # NO client_secret for public clients
            'refresh_token': refresh_token,
            'grant_type': 'refresh_token',
            'scope': ' '.join(MICROSOFT_ONEDRIVE_SCOPES)
        }
        
        print(f"Refreshing Microsoft token for connector {connector.id}")
        response = requests.post(token_url, data=token_data)
        
        if response.status_code != 200:
            print(f"ERROR: Failed to refresh token. Status: {response.status_code}, Response: {response.text}")
            error_text = response.text[:200]
            
            # Check if it's a JWT or authentication error - delete connector
            if "JWT" in error_text or "invalid_grant" in error_text or "expired" in error_text.lower():
                print(f"Deleting OneDrive connector due to authentication failure for connector {connector.id}")
                db.delete(connector)
                db.commit()
            else:
                connector.sync_status = 'error'
                connector.error_message = f'Failed to refresh token: {error_text}'
                db.commit()
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Failed to refresh Microsoft token: {error_text}"
            )
        
        tokens = response.json()
        new_access_token = tokens.get('access_token')
        
        if not new_access_token:
            print(f"ERROR: No access token in response: {tokens}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No access token received from Microsoft"
            )
        
        print(f"Successfully refreshed token for connector {connector.id}")
        
        # Update connector with new tokens
        connector.encrypted_access_token = encrypt_token(new_access_token)
        if 'refresh_token' in tokens:  # Microsoft may return a new refresh token
            connector.encrypted_refresh_token = encrypt_token(tokens['refresh_token'])
        connector.token_expiry = datetime.now(timezone.utc) + timedelta(seconds=tokens.get('expires_in', 3600))
        connector.sync_status = 'connected'
        connector.error_message = None
        db.commit()
        
        return new_access_token