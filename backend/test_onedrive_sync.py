#!/usr/bin/env python
"""Test OneDrive sync functionality"""

import requests
from database import SessionLocal
from models import User, Connector
from onedrive_services import OneDriveService

def test_onedrive_sync():
    db = SessionLocal()
    try:
        # Find the user
        user = db.query(User).filter(User.email == '69legendt@gmail.com').first()
        
        if not user:
            print("User not found!")
            return
            
        print(f"User found: {user.email} (ID: {user.id})")
        
        # Check OneDrive connector
        connector = db.query(Connector).filter(
            Connector.user_id == user.id,
            Connector.service_name == 'onedrive'
        ).first()
        
        if not connector or not connector.encrypted_access_token:
            print("OneDrive not connected!")
            return
        
        print("OneDrive connected! Fetching files...")
        
        # List OneDrive files
        files = OneDriveService.list_drive_files(db, user.id)
        print(f"\nFound {len(files)} files in OneDrive:")
        
        # Show first 5 files
        for i, file in enumerate(files[:5]):
            is_folder = 'folder' in file
            file_type = "Folder" if is_folder else "File"
            print(f"  {i+1}. [{file_type}]: {file.get('name')} (ID: {file.get('id')})")
        
        if len(files) > 5:
            print(f"  ... and {len(files) - 5} more")
        
        # Try to sync the first non-folder file
        print("\n" + "=" * 50)
        print("ATTEMPTING TO SYNC A FILE:")
        print("=" * 50)
        
        for file in files:
            if 'folder' not in file:
                file_id = file.get('id')
                file_name = file.get('name')
                print(f"\nSyncing file: {file_name} (ID: {file_id})")
                
                try:
                    result = OneDriveService.ingest_single_file(db, user.id, file_id)
                    print(f"Success! Result: {result}")
                except Exception as e:
                    print(f"Error: {str(e)}")
                
                break
        else:
            print("No files found to sync (only folders)")
            
    finally:
        db.close()

if __name__ == "__main__":
    test_onedrive_sync()