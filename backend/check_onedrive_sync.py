#!/usr/bin/env python
"""Check OneDrive sync status"""

from database import SessionLocal
from models import SyncedFile, User, Connector

def check_onedrive_sync():
    db = SessionLocal()
    try:
        # Find the user
        user = db.query(User).filter(User.email == '69legendt@gmail.com').first()
        
        if not user:
            print("User not found!")
            return
            
        print(f"User found: {user.email} (ID: {user.id})")
        print("-" * 50)
        
        # Check OneDrive connector
        onedrive = db.query(Connector).filter(
            Connector.user_id == user.id,
            Connector.service_name == 'onedrive'
        ).first()
        
        if onedrive:
            print(f"OneDrive connected: {onedrive.service_email}")
            print(f"Sync status: {onedrive.sync_status}")
            print(f"Last synced: {onedrive.last_synced}")
        else:
            print("OneDrive not connected")
            return
        
        print("\n" + "=" * 50)
        print("SYNCED FILES:")
        print("=" * 50)
        
        # Check all synced files
        all_synced = db.query(SyncedFile).filter(
            SyncedFile.user_email == user.email
        ).all()
        
        google_drive_files = [f for f in all_synced if f.source_type == 'google_drive']
        onedrive_files = [f for f in all_synced if f.source_type == 'onedrive']
        
        print(f"\nGoogle Drive files: {len(google_drive_files)}")
        for f in google_drive_files[:5]:  # Show first 5
            print(f"  - {f.file_name} (ID: {f.file_id})")
        if len(google_drive_files) > 5:
            print(f"  ... and {len(google_drive_files) - 5} more")
        
        print(f"\nOneDrive files: {len(onedrive_files)}")
        if onedrive_files:
            for f in onedrive_files[:10]:  # Show first 10
                print(f"  - {f.file_name} (ID: {f.file_id})")
            if len(onedrive_files) > 10:
                print(f"  ... and {len(onedrive_files) - 10} more")
        else:
            print("  No OneDrive files synced yet!")
            
    finally:
        db.close()

if __name__ == "__main__":
    check_onedrive_sync()