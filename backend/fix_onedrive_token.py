"""
Script to fix OneDrive token by forcing a refresh
"""
import os
import requests
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import User, Connector
from security import decrypt_token, encrypt_token
from datetime import datetime, timezone, timedelta
from connector_service import ConnectorService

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

def test_and_fix_token():
    """Test the current token and try to refresh if invalid"""
    db = SessionLocal()
    try:
        # Get the OneDrive connector
        connector = db.query(Connector).filter(
            Connector.service_name == 'onedrive',
            Connector.is_active == True
        ).first()
        
        if not connector:
            print("No active OneDrive connector found")
            return
        
        print(f"Found OneDrive connector for user {connector.service_email}")
        
        # Try to decrypt and test the current token
        if connector.encrypted_access_token:
            try:
                current_token = decrypt_token(connector.encrypted_access_token)
                print(f"Current token preview: {current_token[:50]}...")
                
                # Test the token with a simple API call
                headers = {'Authorization': f'Bearer {current_token}'}
                test_response = requests.get('https://graph.microsoft.com/v1.0/me', headers=headers)
                
                if test_response.status_code == 200:
                    print("[OK] Current token is valid!")
                    user_info = test_response.json()
                    print(f"  User: {user_info.get('displayName')} ({user_info.get('userPrincipalName')})")
                    return
                else:
                    print(f"[ERROR] Current token is invalid: {test_response.status_code}")
                    print(f"  Error: {test_response.text[:200]}")
            except Exception as e:
                print(f"Error testing current token: {e}")
        
        # Try to refresh the token
        print("\nAttempting to refresh the token...")
        
        try:
            new_token = ConnectorService.refresh_microsoft_token(db, connector)
            print(f"[OK] Token refreshed successfully!")
            print(f"  New token preview: {new_token[:50]}...")
            
            # Test the new token
            headers = {'Authorization': f'Bearer {new_token}'}
            test_response = requests.get('https://graph.microsoft.com/v1.0/me', headers=headers)
            
            if test_response.status_code == 200:
                print("[OK] New token is valid and working!")
                user_info = test_response.json()
                print(f"  User: {user_info.get('displayName')} ({user_info.get('userPrincipalName')})")
            else:
                print(f"[ERROR] New token still invalid: {test_response.status_code}")
                print(f"  Error: {test_response.text[:200]}")
                print("\n[WARNING] User needs to reconnect OneDrive from the profile page")
                
                # Mark connector as needing reconnection
                connector.is_active = False
                connector.sync_status = 'error'
                connector.error_message = 'Token refresh failed - reconnection required'
                db.commit()
                
        except Exception as e:
            print(f"[ERROR] Failed to refresh token: {e}")
            print("\n[WARNING] User needs to reconnect OneDrive from the profile page")
            
            # Mark connector as needing reconnection
            connector.is_active = False
            connector.sync_status = 'error'
            connector.error_message = f'Token refresh failed: {str(e)[:200]}'
            db.commit()
            
    except Exception as e:
        print(f"Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    print("Testing and Fixing OneDrive Token")
    print("=" * 50)
    test_and_fix_token()