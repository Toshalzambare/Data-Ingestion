"""
Authentication and Connector Routes
All endpoints for user authentication and service connections
"""

from fastapi import APIRouter, Depends, Request, Response, HTTPException, status, Query
from fastapi.responses import RedirectResponse, JSONResponse
from sqlalchemy.orm import Session
from typing import List, Optional
import json
import os

from database import get_db
from auth_service import (
    AuthService, UserCreate, UserLogin, PasswordReset, 
    PasswordResetConfirm, PasswordChange, UserUpdate,
    ForgotPasswordRequest, VerifyOTPRequest, ResetPasswordRequest
)
from connector_service import ConnectorService, ConnectorStatus, ConnectRequest, DisconnectRequest
from models import User, Connector

router = APIRouter(prefix="/auth", tags=["authentication"])


# ============= Authentication Endpoints =============

@router.post("/register")
async def register(user_data: UserCreate, db: Session = Depends(get_db)):
    """Register a new user with email/password"""
    user = AuthService.create_user(db, user_data)
    return {
        "message": "Registration successful. Please check your email to verify your account.",
        "user": {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "name": user.name
        }
    }


@router.post("/login")
async def login(
    response: Response,
    login_data: UserLogin,
    db: Session = Depends(get_db)
):
    """Login with username/email and password"""
    user = AuthService.authenticate_user(db, login_data)
    
    # Create JWT token
    token = AuthService.create_jwt_token(user.id, user.email)
    
    # Set cookie (secure flag only in production)
    is_production = os.getenv("ENVIRONMENT", "development") == "production"
    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        secure=is_production,  # Only use secure in production
        samesite="lax",
        max_age=86400  # 24 hours
    )
    
    # Also return token in response for API testing
    response_data = {
        "access_token": token,
        "token_type": "bearer",
        "message": "Login successful",
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "username": user.username,
            "profile_picture": user.profile_picture
        }
    }
    
    # Trigger delta sync for Google Drive if user has connected it
    print(f"\n=== LOGIN DELTA SYNC CHECK for {user.email} ===")
    
    # Check BOTH old method (users.encrypted_refresh_token) AND new method (Connector table)
    google_drive_connector = db.query(Connector).filter(
        Connector.user_id == user.id,
        Connector.service_name == 'google_drive'
    ).first()
    
    has_google_drive = bool(user.encrypted_refresh_token) or (google_drive_connector and google_drive_connector.encrypted_refresh_token)
    print(f"Has Google Drive (old method): {bool(user.encrypted_refresh_token)}")
    print(f"Has Google Drive (new method): {bool(google_drive_connector and google_drive_connector.encrypted_refresh_token)}")
    
    if has_google_drive:
        from celery_worker import delta_drive_sync_task
        from google_services import watch_google_drive
        
        print(f"TRIGGERING GOOGLE DRIVE DELTA SYNC for {user.email} after username/password login")
        task = delta_drive_sync_task.delay(user.email)
        print(f"Task ID: {task.id}")
        
        # Renew webhook subscription if configured
        try:
            watch_google_drive(user.email)
            print(f"Webhook setup successful")
        except Exception as e:
            print(f"WARNING: Failed to setup webhook: {e}")
    else:
        print(f"WARNING: No Google Drive connected for {user.email} - skipping delta sync")
    
    # Trigger OneDrive delta sync if connected
    connector = db.query(Connector).filter(
        Connector.user_id == user.id,
        Connector.service_name == 'onedrive'
    ).first()
    
    print(f"Has OneDrive connector: {bool(connector)}")
    if connector:
        print(f"Has OneDrive access token: {bool(connector.encrypted_access_token)}")
    
    if connector and connector.encrypted_access_token:
        from celery_worker import delta_onedrive_sync_task
        print(f"TRIGGERING ONEDRIVE DELTA SYNC for user {user.id} after login")
        task = delta_onedrive_sync_task.delay(user.id)
        print(f"Task ID: {task.id}")
    else:
        print(f"[WARNING] No OneDrive connected for user {user.id} - skipping delta sync")
    
    print(f"=== END LOGIN DELTA SYNC CHECK ===")
    
    return response_data


@router.get("/google/login")
async def google_login():
    """Initiate Google OAuth login (for authentication only)"""
    # For authentication, we only need basic profile info, not Drive/Gmail access
    from google_auth_oauthlib.flow import Flow
    
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
    REDIRECT_URI = "http://localhost:8000/auth/google/callback"
    
    # Authentication-only scopes
    AUTH_SCOPES = [
        'https://www.googleapis.com/auth/userinfo.profile',
        'https://www.googleapis.com/auth/userinfo.email',
        'openid'
    ]
    
    CLIENT_CONFIG = {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [REDIRECT_URI],
        }
    }
    
    flow = Flow.from_client_config(
        client_config=CLIENT_CONFIG,
        scopes=AUTH_SCOPES,
        redirect_uri=REDIRECT_URI
    )
    
    auth_url, _ = flow.authorization_url(
        access_type='offline',
        prompt='select_account'  # Changed from 'consent' to 'select_account'
    )
    
    return RedirectResponse(url=auth_url)


@router.get("/google/callback")
async def google_callback(
    code: str,
    response: Response,
    db: Session = Depends(get_db)
):
    """Handle Google OAuth callback for authentication"""
    try:
        from google_auth_oauthlib.flow import Flow
        import requests
        
        GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
        GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
        REDIRECT_URI = "http://localhost:8000/auth/google/callback"
        
        AUTH_SCOPES = [
            'https://www.googleapis.com/auth/userinfo.profile',
            'https://www.googleapis.com/auth/userinfo.email',
            'openid'
        ]
        
        CLIENT_CONFIG = {
            "web": {
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [REDIRECT_URI],
            }
        }
        
        flow = Flow.from_client_config(
            client_config=CLIENT_CONFIG,
            scopes=AUTH_SCOPES,
            redirect_uri=REDIRECT_URI
        )
        
        flow.fetch_token(code=code)
        credentials = flow.credentials
        
        # Get user info
        userinfo_response = requests.get(
            'https://www.googleapis.com/oauth2/v1/userinfo',
            headers={'Authorization': f'Bearer {credentials.token}'}
        )
        google_data = userinfo_response.json()
        
        # Authenticate or create user
        user = AuthService.authenticate_google_user(db, google_data)
        
        # Check if user has Google Drive connected and trigger delta sync
        print(f"\n=== GOOGLE OAUTH LOGIN DELTA SYNC CHECK for {user.email} ===")
        
        # Check BOTH old method (users.encrypted_refresh_token) AND new method (Connector table)
        from models import Connector
        google_drive_connector = db.query(Connector).filter(
            Connector.user_id == user.id,
            Connector.service_name == 'google_drive'
        ).first()
        
        has_google_drive = bool(user.encrypted_refresh_token) or (google_drive_connector and google_drive_connector.encrypted_refresh_token)
        print(f"Has Google Drive (old method): {bool(user.encrypted_refresh_token)}")
        print(f"Has Google Drive (new method): {bool(google_drive_connector and google_drive_connector.encrypted_refresh_token)}")
        
        if has_google_drive:
            from celery_worker import delta_drive_sync_task
            from google_services import watch_google_drive
            
            print(f"TRIGGERING GOOGLE DRIVE DELTA SYNC for {user.email} after Google OAuth login")
            task = delta_drive_sync_task.delay(user.email)
            print(f"Task ID: {task.id}")
            
            # Try to setup webhook
            try:
                watch_google_drive(user.email)
                print(f"Webhook setup successful")
            except Exception as e:
                print(f"WARNING: Failed to setup webhook: {e}")
        else:
            print(f"WARNING: No Google Drive refresh token for {user.email} - skipping delta sync")
        
        # Check if user has OneDrive connected and trigger delta sync
        from models import Connector
        connector = db.query(Connector).filter(
            Connector.user_id == user.id,
            Connector.service_name == "onedrive"
        ).first()
        
        print(f"Has OneDrive connector: {bool(connector)}")
        if connector:
            print(f"Has OneDrive access token: {bool(connector.encrypted_access_token)}")
        
        if connector and connector.encrypted_access_token:
            from celery_worker import delta_onedrive_sync_task
            print(f"TRIGGERING ONEDRIVE DELTA SYNC for user {user.id} after Google OAuth login")
            task = delta_onedrive_sync_task.delay(user.id)
            print(f"Task ID: {task.id}")
        else:
            print(f"[WARNING] No OneDrive connected for user {user.id} - skipping delta sync")
        
        print(f"=== END GOOGLE OAUTH LOGIN DELTA SYNC CHECK ===")
        
        # Create JWT token
        token = AuthService.create_jwt_token(user.id, user.email)
        
        # Set cookie and redirect to frontend
        FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
        response = RedirectResponse(url=f"{FRONTEND_URL}/")
        is_production = os.getenv("ENVIRONMENT", "development") == "production"
        response.set_cookie(
            key="session_token",
            value=token,
            httponly=True,
            secure=is_production,  # Only use secure in production
            samesite="lax",
            max_age=86400
        )
        
        return response
        
    except Exception as e:
        print(f"Google auth error: {e}")
        FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
        return RedirectResponse(url=f"{FRONTEND_URL}/login?error=auth_failed")


@router.post("/logout")
async def logout(response: Response):
    """Logout and clear session"""
    response.delete_cookie("session_token")
    return {"message": "Logged out successfully"}


@router.get("/verify-email")
async def verify_email(
    token: str = Query(...),
    db: Session = Depends(get_db)
):
    """Verify email address with token"""
    import os
    user = AuthService.verify_email(db, token)
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
    return RedirectResponse(url=f"{frontend_url}/login?verified=true")


@router.post("/forgot-password")
async def forgot_password(
    request_data: ForgotPasswordRequest,
    db: Session = Depends(get_db)
):
    """Send OTP to user's email for password recovery"""
    AuthService.send_password_reset_otp(db, request_data.email)
    return {
        "message": "If an account exists with this email, a verification code has been sent."
    }


@router.post("/verify-otp")
async def verify_otp(
    verify_data: VerifyOTPRequest,
    db: Session = Depends(get_db)
):
    """Verify OTP and return reset token"""
    reset_token = AuthService.verify_otp(db, verify_data.email, verify_data.otp)
    return {
        "message": "OTP verified successfully",
        "reset_token": reset_token
    }


@router.post("/resend-otp")
async def resend_otp(
    request_data: ForgotPasswordRequest,
    db: Session = Depends(get_db)
):
    """Resend OTP to user's email"""
    AuthService.send_password_reset_otp(db, request_data.email)
    return {
        "message": "New verification code has been sent if the email exists."
    }


@router.post("/reset-password")
async def reset_password(
    reset_data: ResetPasswordRequest,
    db: Session = Depends(get_db)
):
    """Reset password with token"""
    user = AuthService.reset_password_with_token(db, reset_data.token, reset_data.new_password)
    return {
        "message": "Password reset successful. You can now login with your new password."
    }


@router.get("/user-info")
async def get_user_info(
    email: str = Query(...),
    db: Session = Depends(get_db)
):
    """Get basic user info for password reset screen"""
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return {
        "username": user.username,
        "name": user.name,
        "email": user.email
    }


@router.post("/password-reset")
async def request_password_reset(
    reset_data: PasswordReset,
    db: Session = Depends(get_db)
):
    """Request a password reset email (deprecated - use /forgot-password)"""
    AuthService.request_password_reset(db, reset_data.email)
    return {
        "message": "If an account exists with this email, a password reset link has been sent."
    }


@router.post("/password-reset/confirm")
async def reset_password_old(
    reset_data: PasswordResetConfirm,
    db: Session = Depends(get_db)
):
    """Reset password with token (deprecated - use /reset-password)"""
    user = AuthService.reset_password(db, reset_data.token, reset_data.new_password)
    return {
        "message": "Password reset successful. You can now login with your new password."
    }


@router.get("/me")
async def get_current_user(
    request: Request,
    db: Session = Depends(get_db)
):
    """Get current authenticated user"""
    user = AuthService.get_current_user(request, db)
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "username": user.username,
        "profile_picture": user.profile_picture,
        "mobile_number": user.mobile_number,
        "email_verified": user.email_verified,
        "created_at": user.created_at,
        "has_password": bool(user.hashed_password)
    }


@router.put("/me")
async def update_profile(
    update_data: UserUpdate,
    request: Request,
    db: Session = Depends(get_db)
):
    """Update user profile"""
    user = AuthService.get_current_user(request, db)
    updated_user = AuthService.update_user_profile(db, user.id, update_data)
    
    return {
        "message": "Profile updated successfully",
        "user": {
            "id": updated_user.id,
            "email": updated_user.email,
            "name": updated_user.name,
            "username": updated_user.username,
            "profile_picture": updated_user.profile_picture,
            "mobile_number": updated_user.mobile_number
        }
    }


@router.post("/me/change-password")
async def change_password(
    password_data: PasswordChange,
    request: Request,
    db: Session = Depends(get_db)
):
    """Change user password"""
    user = AuthService.get_current_user(request, db)
    AuthService.change_password(
        db, 
        user.id, 
        password_data.current_password, 
        password_data.new_password
    )
    
    return {"message": "Password changed successfully"}


# ============= Connector Endpoints =============

@router.get("/connectors")
async def get_connectors(
    request: Request,
    db: Session = Depends(get_db)
) -> List[ConnectorStatus]:
    """Get all connectors for the current user"""
    user = AuthService.get_current_user(request, db)
    return ConnectorService.get_user_connectors(db, user.id)


@router.get("/connectors/status")
async def get_connector_status(
    request: Request,
    db: Session = Depends(get_db)
):
    """Get simplified connector status for permission gating"""
    user = AuthService.get_current_user(request, db)
    return ConnectorService.get_connector_status(db, user.id)


@router.get("/connectors/available")
async def get_available_connectors():
    """Get list of all available connector services"""
    return ConnectorService.get_available_connectors()


@router.post("/connectors/connect")
async def connect_service(
    connect_data: ConnectRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """Initiate OAuth flow for a service connector"""
    user = AuthService.get_current_user(request, db)
    
    # Route to appropriate OAuth provider
    if connect_data.service_name in ['google_drive', 'gmail', 'google_calendar', 'google_photos']:
        auth_url = ConnectorService.initiate_google_connector(
            connect_data.service_name,
            user.id,
            connect_data.return_url
        )
    elif connect_data.service_name == 'onedrive':
        auth_url = ConnectorService.initiate_microsoft_connector(
            connect_data.service_name,
            user.id,
            connect_data.return_url
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unknown service"
        )
    
    return {"auth_url": auth_url}


@router.get("/connectors/callback/{service_name}")
async def connector_callback(
    service_name: str,
    code: str,
    state: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Handle OAuth callback for service connectors"""
    try:
        # Parse state
        state_data = json.loads(state) if state else {}
        
        # Handle callback based on service
        if service_name in ['google_drive', 'gmail', 'google_calendar', 'google_photos']:
            connector = ConnectorService.handle_google_callback(db, service_name, code, state_data)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unknown service"
            )
        
        # Redirect back to frontend
        import os
        frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
        return_url = state_data.get('return_url', f"{frontend_url}/profile/connectors")
        return RedirectResponse(url=f"{return_url}?connected={service_name}")
        
    except Exception as e:
        print(f"Connector callback error: {e}")
        import os
        frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
        return RedirectResponse(
            url=f"{frontend_url}/profile/connectors?error=connection_failed"
        )


@router.get("/microsoft/callback")
async def microsoft_callback(
    code: str,
    state: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Handle Microsoft OAuth callback for OneDrive"""
    try:
        # Parse state
        state_data = json.loads(state) if state else {}
        
        # Handle Microsoft callback
        connector = ConnectorService.handle_microsoft_callback(db, code, state_data)
        
        # Trigger OneDrive delta sync for returning users
        from celery_worker import delta_onedrive_sync_task
        user_id = state_data.get('user_id')
        if user_id:
            delta_onedrive_sync_task.delay(user_id)
        
        # Redirect back to frontend
        import os
        frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
        return_url = state_data.get('return_url', f"{frontend_url}/profile/connectors")
        return RedirectResponse(url=f"{return_url}?connected=onedrive")
        
    except Exception as e:
        print(f"Microsoft callback error: {e}")
        import os
        frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
        return RedirectResponse(
            url=f"{frontend_url}/profile/connectors?error=connection_failed"
        )


@router.post("/connectors/disconnect")
async def disconnect_service(
    disconnect_data: DisconnectRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """Disconnect a service"""
    user = AuthService.get_current_user(request, db)
    return ConnectorService.disconnect_service(db, user.id, disconnect_data.service_name)


@router.get("/connectors/{service_name}/tokens")
async def get_service_tokens(
    service_name: str,
    request: Request,
    db: Session = Depends(get_db)
):
    """Get tokens for a specific service (internal use only)"""
    user = AuthService.get_current_user(request, db)
    
    # This endpoint should be protected and only used internally
    # Add additional security checks as needed
    
    tokens = ConnectorService.get_connector_tokens(db, user.id, service_name)
    return tokens