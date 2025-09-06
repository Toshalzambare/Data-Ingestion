"""
Authentication Service Module
Handles all authentication-related operations including:
- Email/password authentication
- Google OAuth authentication
- JWT token management
- Email verification
- Password reset
"""

import os
import secrets
import string
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from jose import jwt, JWTError
from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Request, Response
from pydantic import BaseModel, EmailStr, validator
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from models import User, EmailVerificationToken, PasswordResetToken
from security import get_password_hash, verify_password
from database import SessionLocal
from dotenv import load_dotenv

load_dotenv()

# Configuration
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-this")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24
EMAIL_VERIFICATION_EXPIRY_HOURS = 48
PASSWORD_RESET_EXPIRY_HOURS = 1
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

# Email configuration
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
FROM_EMAIL = os.getenv("FROM_EMAIL", SMTP_USERNAME)


# Pydantic models for request/response
class UserCreate(BaseModel):
    email: EmailStr
    username: str
    password: str
    name: Optional[str] = None
    
    @validator('username')
    def username_validation(cls, v):
        if len(v) < 3:
            raise ValueError('Username must be at least 3 characters')
        if not v.replace('_', '').replace('-', '').isalnum():
            raise ValueError('Username can only contain letters, numbers, underscores, and hyphens')
        return v.lower()
    
    @validator('password')
    def password_validation(cls, v):
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters')
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.islower() for c in v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        return v


class UserLogin(BaseModel):
    username_or_email: str
    password: str


class PasswordReset(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str
    
    @validator('new_password')
    def password_validation(cls, v):
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters')
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.islower() for c in v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        return v


class UserUpdate(BaseModel):
    name: Optional[str] = None
    mobile_number: Optional[str] = None
    profile_picture: Optional[str] = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str
    
    @validator('new_password')
    def password_validation(cls, v):
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters')
        return v


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    otp: str
    
    @validator('otp')
    def otp_validation(cls, v):
        if len(v) != 6 or not v.isdigit():
            raise ValueError('OTP must be 6 digits')
        return v


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str
    
    @validator('new_password')
    def password_validation(cls, v):
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters')
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.islower() for c in v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        return v


class AuthService:
    """Service class for authentication operations"""
    
    @staticmethod
    def generate_token(length: int = 32) -> str:
        """Generate a secure random token"""
        alphabet = string.ascii_letters + string.digits
        return ''.join(secrets.choice(alphabet) for _ in range(length))
    
    @staticmethod
    def create_jwt_token(user_id: int, email: str) -> str:
        """Create a JWT token for a user"""
        payload = {
            "user_id": user_id,
            "email": email,
            "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)
        }
        return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    
    @staticmethod
    def decode_jwt_token(token: str) -> Dict[str, Any]:
        """Decode and validate a JWT token"""
        try:
            payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
            return payload
        except JWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token"
            )
    
    @staticmethod
    def send_email(to_email: str, subject: str, body_html: str):
        """Send an email using SMTP"""
        if not SMTP_USERNAME or not SMTP_PASSWORD:
            print(f"Email not configured. Would send to {to_email}: {subject}")
            return
        
        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = FROM_EMAIL
            msg['To'] = to_email
            
            html_part = MIMEText(body_html, 'html')
            msg.attach(html_part)
            
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
                server.starttls()
                server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(msg)
        except Exception as e:
            print(f"Failed to send email: {e}")
    
    @staticmethod
    def create_user(db: Session, user_data: UserCreate) -> User:
        """Create a new user account with email/password"""
        # Check if user exists
        existing_user = db.query(User).filter(
            (User.email == user_data.email) | (User.username == user_data.username)
        ).first()
        
        if existing_user:
            if existing_user.email == user_data.email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email already registered"
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Username already taken"
                )
        
        # Create new user
        hashed_password = get_password_hash(user_data.password)
        user = User(
            email=user_data.email,
            username=user_data.username,
            name=user_data.name or user_data.username,
            hashed_password=hashed_password,
            email_verified=False
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        
        # Create verification token
        verification_token = AuthService.generate_token()
        token_record = EmailVerificationToken(
            user_id=user.id,
            token=verification_token,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=EMAIL_VERIFICATION_EXPIRY_HOURS)
        )
        db.add(token_record)
        db.commit()
        
        # Send verification email
        verification_link = f"{BACKEND_URL}/auth/verify-email?token={verification_token}"
        email_body = f"""
        <html>
            <body>
                <h2>Welcome to Knowledge Hub!</h2>
                <p>Please verify your email address by clicking the link below:</p>
                <a href="{verification_link}" style="background-color: #4CAF50; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">Verify Email</a>
                <p>Or copy and paste this link into your browser:</p>
                <p>{verification_link}</p>
                <p>This link will expire in 48 hours.</p>
            </body>
        </html>
        """
        AuthService.send_email(user.email, "Verify your email", email_body)
        
        return user
    
    @staticmethod
    def verify_email(db: Session, token: str) -> User:
        """Verify a user's email address"""
        token_record = db.query(EmailVerificationToken).filter(
            EmailVerificationToken.token == token,
            EmailVerificationToken.used == False,
            EmailVerificationToken.expires_at > datetime.now(timezone.utc)
        ).first()
        
        if not token_record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired verification token"
            )
        
        # Mark token as used and verify user
        token_record.used = True
        user = db.query(User).filter(User.id == token_record.user_id).first()
        user.email_verified = True
        db.commit()
        
        return user
    
    @staticmethod
    def authenticate_user(db: Session, login_data: UserLogin) -> User:
        """Authenticate a user with username/email and password"""
        # Find user by username or email
        user = db.query(User).filter(
            (User.username == login_data.username_or_email.lower()) | 
            (User.email == login_data.username_or_email.lower())
        ).first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials"
            )
        
        if not user.hashed_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This account uses social login. Please use 'Login with Google' instead."
            )
        
        if not verify_password(login_data.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials"
            )
        
        if not user.email_verified:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Please verify your email before logging in"
            )
        
        # Update last login
        user.last_login = datetime.now(timezone.utc)
        db.commit()
        
        return user
    
    @staticmethod
    def authenticate_google_user(db: Session, google_user_info: Dict) -> User:
        """Authenticate or create a user from Google OAuth"""
        email = google_user_info.get("email")
        
        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email not provided by Google"
            )
        
        # Find or create user
        user = db.query(User).filter(User.email == email).first()
        
        if not user:
            # Create new user from Google info
            user = User(
                email=email,
                name=google_user_info.get("name", email.split("@")[0]),
                profile_picture=google_user_info.get("picture"),
                email_verified=True  # Google emails are pre-verified
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        else:
            # Update existing user info from Google
            user.last_login = datetime.now(timezone.utc)
            if not user.profile_picture and google_user_info.get("picture"):
                user.profile_picture = google_user_info.get("picture")
            if not user.name and google_user_info.get("name"):
                user.name = google_user_info.get("name")
            db.commit()
        
        return user
    
    @staticmethod
    def request_password_reset(db: Session, email: str):
        """Request a password reset for a user"""
        user = db.query(User).filter(User.email == email).first()
        
        if not user:
            # Don't reveal if email exists
            return
        
        if not user.hashed_password:
            # User uses social login
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This account uses social login. Please use 'Login with Google' to access your account."
            )
        
        # Create reset token
        reset_token = AuthService.generate_token()
        token_record = PasswordResetToken(
            user_id=user.id,
            token=reset_token,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=PASSWORD_RESET_EXPIRY_HOURS)
        )
        db.add(token_record)
        db.commit()
        
        # Send reset email
        reset_link = f"{FRONTEND_URL}/reset-password?token={reset_token}"
        email_body = f"""
        <html>
            <body>
                <h2>Password Reset Request</h2>
                <p>You requested a password reset. Click the link below to reset your password:</p>
                <a href="{reset_link}" style="background-color: #4CAF50; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">Reset Password</a>
                <p>Or copy and paste this link into your browser:</p>
                <p>{reset_link}</p>
                <p>This link will expire in 1 hour.</p>
                <p>If you didn't request this, please ignore this email.</p>
            </body>
        </html>
        """
        AuthService.send_email(user.email, "Password Reset Request", email_body)
    
    @staticmethod
    def reset_password(db: Session, token: str, new_password: str) -> User:
        """Reset a user's password using a reset token"""
        token_record = db.query(PasswordResetToken).filter(
            PasswordResetToken.token == token,
            PasswordResetToken.used == False,
            PasswordResetToken.expires_at > datetime.now(timezone.utc)
        ).first()
        
        if not token_record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset token"
            )
        
        # Mark token as used and update password
        token_record.used = True
        user = db.query(User).filter(User.id == token_record.user_id).first()
        user.hashed_password = get_password_hash(new_password)
        db.commit()
        
        return user
    
    @staticmethod
    def change_password(db: Session, user_id: int, current_password: str, new_password: str):
        """Change a user's password"""
        user = db.query(User).filter(User.id == user_id).first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        if not user.hashed_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot change password for social login account"
            )
        
        if not verify_password(current_password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect"
            )
        
        user.hashed_password = get_password_hash(new_password)
        db.commit()
        
        return user
    
    @staticmethod
    def update_user_profile(db: Session, user_id: int, update_data: UserUpdate) -> User:
        """Update a user's profile information"""
        user = db.query(User).filter(User.id == user_id).first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        if update_data.name is not None:
            user.name = update_data.name
        if update_data.mobile_number is not None:
            user.mobile_number = update_data.mobile_number
        if update_data.profile_picture is not None:
            user.profile_picture = update_data.profile_picture
        
        user.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user)
        
        return user
    
    @staticmethod
    def get_current_user(request: Request, db: Session) -> User:
        """Get the current authenticated user from JWT token (cookie or Bearer)"""
        # First try to get token from cookie
        token = request.cookies.get("session_token")
        
        # If no cookie, try Bearer token from Authorization header
        if not token:
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                token = auth_header.split(" ")[1]
        
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated"
            )
        
        try:
            payload = AuthService.decode_jwt_token(token)
            user_id = payload.get("user_id")
            
            if not user_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid authentication token"
                )
            
            user = db.query(User).filter(User.id == user_id).first()
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User not found"
                )
            
            return user
            
        except JWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token"
            )
    
    @staticmethod
    def generate_otp() -> str:
        """Generate a 6-digit OTP"""
        import random
        return ''.join([str(random.randint(0, 9)) for _ in range(6)])
    
    @staticmethod
    def send_password_reset_otp(db: Session, email: str):
        """Send OTP for password reset via email"""
        user = db.query(User).filter(User.email == email).first()
        
        # Don't reveal if user exists or not for security
        if not user:
            return
        
        # Generate OTP
        otp_code = AuthService.generate_otp()
        
        # Delete any existing OTP tokens for this user
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id
        ).delete()
        
        # Create new OTP token record
        token_record = PasswordResetToken(
            user_id=user.id,
            token=otp_code,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
            used=False
        )
        db.add(token_record)
        db.commit()
        
        # Send OTP email
        email_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #667eea;">Password Recovery</h2>
                    <p>Hello {user.name or user.username},</p>
                    <p>You requested to recover your account. Your username is: <strong>@{user.username}</strong></p>
                    <p>Your verification code is:</p>
                    <div style="background-color: #f3f4f6; padding: 20px; text-align: center; border-radius: 10px; margin: 20px 0;">
                        <span style="font-size: 32px; font-weight: bold; letter-spacing: 5px; color: #667eea;">{otp_code}</span>
                    </div>
                    <p>This code will expire in 15 minutes.</p>
                    <p>If you didn't request this, please ignore this email and your password will remain unchanged.</p>
                    <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 30px 0;">
                    <p style="font-size: 12px; color: #6b7280;">This is an automated message. Please do not reply to this email.</p>
                </div>
            </body>
        </html>
        """
        AuthService.send_email(user.email, "Password Recovery - Verification Code", email_body)
    
    @staticmethod
    def verify_otp(db: Session, email: str, otp: str) -> str:
        """Verify OTP and return a reset token"""
        user = db.query(User).filter(User.email == email).first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid email or OTP"
            )
        
        # Check OTP
        token_record = db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.token == otp,
            PasswordResetToken.used == False,
            PasswordResetToken.expires_at > datetime.now(timezone.utc)
        ).first()
        
        if not token_record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired OTP"
            )
        
        # Mark OTP as used
        token_record.used = True
        
        # Generate a secure reset token
        reset_token = AuthService.generate_token(48)
        
        # Create new token record for password reset
        new_token = PasswordResetToken(
            user_id=user.id,
            token=reset_token,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            used=False
        )
        db.add(new_token)
        db.commit()
        
        return reset_token
    
    @staticmethod
    def reset_password_with_token(db: Session, token: str, new_password: str) -> User:
        """Reset password using a verified reset token"""
        token_record = db.query(PasswordResetToken).filter(
            PasswordResetToken.token == token,
            PasswordResetToken.used == False,
            PasswordResetToken.expires_at > datetime.now(timezone.utc)
        ).first()
        
        if not token_record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset token"
            )
        
        # Mark token as used
        token_record.used = True
        
        # Update user's password
        user = db.query(User).filter(User.id == token_record.user_id).first()
        user.hashed_password = get_password_hash(new_password)
        user.updated_at = datetime.now(timezone.utc)
        
        # Clean up old tokens
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used == True
        ).delete()
        
        db.commit()
        db.refresh(user)
        
        return user