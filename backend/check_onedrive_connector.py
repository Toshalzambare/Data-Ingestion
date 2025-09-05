#!/usr/bin/env python
"""Check OneDrive connector status in database"""

from database import SessionLocal
from models import Connector, User

def check_onedrive_connection():
    db = SessionLocal()
    try:
        # Find the user
        user = db.query(User).filter(User.email == '69legendt@gmail.com').first()
        
        if not user:
            print("User not found!")
            return
            
        print(f"User found: {user.email} (ID: {user.id})")
        print("-" * 50)
        
        # Check all connectors
        connectors = db.query(Connector).filter(Connector.user_id == user.id).all()
        
        if not connectors:
            print("No connectors found for this user")
        else:
            print(f"Found {len(connectors)} connector(s):")
            for conn in connectors:
                print(f"\nService: {conn.service_name}")
                print(f"  Active: {conn.is_active}")
                print(f"  Service Email: {conn.service_email}")
                print(f"  Has Access Token: {bool(conn.encrypted_access_token)}")
                print(f"  Has Refresh Token: {bool(conn.encrypted_refresh_token)}")
                print(f"  Connected At: {conn.connected_at}")
                print(f"  Last Synced: {conn.last_synced}")
                print(f"  Sync Status: {conn.sync_status}")
                if conn.error_message:
                    print(f"  Error: {conn.error_message}")
        
        # Check specifically for OneDrive
        onedrive = db.query(Connector).filter(
            Connector.user_id == user.id,
            Connector.service_name == 'onedrive'
        ).first()
        
        print("\n" + "=" * 50)
        if onedrive:
            print("OneDrive connector found!")
            if not onedrive.encrypted_access_token:
                print("WARNING: No access token stored!")
            if not onedrive.is_active:
                print("WARNING: Connector is not active!")
        else:
            print("OneDrive connector NOT found in database!")
            
    finally:
        db.close()

if __name__ == "__main__":
    check_onedrive_connection()