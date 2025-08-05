# --- REPLACE the entire content of google_services.py with this ---

import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv

# Imports for database access and decryption
from database import SessionLocal
from models import User
from security import decrypt_token

load_dotenv()

# Load Google client secrets from environment
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")


def _get_credentials_for_user(user_email: str) -> Credentials | None:
    """
    Internal function to retrieve and build Google credentials for a user
    from the database.
    """
    db = SessionLocal()
    try:
        # Find the user in the database by their email
        db_user = db.query(User).filter(User.email == user_email).first()
        if not db_user or not db_user.encrypted_refresh_token:
            print(f"--- No refresh token found in DB for user {user_email} ---")
            return None

        # Decrypt the stored refresh token
        refresh_token = decrypt_token(db_user.encrypted_refresh_token)
        
        # Reconstruct the credentials object
        creds = Credentials.from_authorized_user_info(
            info={
                "refresh_token": refresh_token,
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        )
        return creds
    finally:
        db.close()


def list_drive_files(user_email: str):
    """Lists the user's 20 most recent files from Google Drive."""
    
    # Get the user's credentials from our database
    creds = _get_credentials_for_user(user_email)
    
    if not creds:
        return {"error": "User credentials not found or are invalid. Please try signing in again."}

    try:
        # Build the Google Drive API service object
        service = build('drive', 'v3', credentials=creds)
        
        # Call the Drive v3 API to list files
        results = service.files().list(
            pageSize=20, 
            fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
            orderBy="modifiedTime desc" # Show most recent files first
        ).execute()
        
        items = results.get('files', [])
        print(f"--- Successfully fetched {len(items)} files from Google Drive for {user_email} ---")
        return {"files": items}

    except HttpError as error:
        print(f'An error occurred while calling Drive API: {error}')
        return {"error": str(error)}