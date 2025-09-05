"""
Script to check OneDrive token status and fix if needed
"""
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import User, Connector
from security import decrypt_token, encrypt_token
from datetime import datetime, timezone

# Load environment variables
load_dotenv()

# Database connection
POSTGRES_USER = os.getenv("POSTGRES_USER")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")
POSTGRES_DB = os.getenv("POSTGRES_DB")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
DATABASE_URL = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:5432/{POSTGRES_DB}?sslmode=disable"

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def check_onedrive_tokens():
    """Check all OneDrive connectors and their tokens"""
    db = SessionLocal()
    try:
        # Get all OneDrive connectors
        connectors = db.query(Connector).filter(
            Connector.service_name == 'onedrive',
            Connector.is_active == True
        ).all()
        
        print(f"Found {len(connectors)} OneDrive connector(s)")
        
        for connector in connectors:
            print(f"\n=== Connector ID: {connector.id}, User ID: {connector.user_id} ===")
            print(f"Service Email: {connector.service_email}")
            print(f"Connected At: {connector.connected_at}")
            print(f"Token Expiry: {connector.token_expiry}")
            print(f"Sync Status: {connector.sync_status}")
            
            # Check if token is expired
            if connector.token_expiry:
                token_expiry = connector.token_expiry
                if token_expiry.tzinfo is None:
                    token_expiry = token_expiry.replace(tzinfo=timezone.utc)
                
                is_expired = datetime.now(timezone.utc) > token_expiry
                print(f"Token Expired: {is_expired}")
            
            # Try to decrypt the token
            try:
                if connector.encrypted_access_token:
                    token = decrypt_token(connector.encrypted_access_token)
                    if token:
                        # Check if it's a valid JWT (should have 2 dots)
                        dot_count = token.count('.')
                        print(f"Token format: {'Valid JWT' if dot_count >= 2 else 'Invalid'} ({dot_count} dots)")
                        print(f"Token preview: {token[:50]}..." if len(token) > 50 else token)
                        
                        # Check if token looks corrupted
                        if dot_count < 2 or len(token) < 20:
                            print("⚠️  WARNING: Token appears to be corrupted or invalid!")
                            print("   User needs to reconnect OneDrive")
                    else:
                        print("⚠️  WARNING: Token decrypted to empty string!")
                else:
                    print("⚠️  WARNING: No encrypted access token found!")
                    
                # Check refresh token
                if connector.encrypted_refresh_token:
                    refresh_token = decrypt_token(connector.encrypted_refresh_token)
                    if refresh_token:
                        print(f"Refresh token exists: Yes (length: {len(refresh_token)})")
                    else:
                        print("⚠️  WARNING: Refresh token decrypted to empty!")
                else:
                    print("⚠️  WARNING: No encrypted refresh token found!")
                    
            except Exception as e:
                print(f"❌ ERROR decrypting tokens: {e}")
                print("   This connector needs to be reconnected!")
                
        if not connectors:
            print("No active OneDrive connectors found")
            
    except Exception as e:
        print(f"Error checking OneDrive tokens: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    print("Checking OneDrive Token Status...")
    print("=" * 50)
    check_onedrive_tokens()