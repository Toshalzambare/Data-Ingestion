"""
Debug script to check how Google Drive folder files are stored
"""
from database import SessionLocal
from models import SyncedFile
from minio import Minio

# MinIO client
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)

db = SessionLocal()
try:
    # Get all Google Drive files
    files = db.query(SyncedFile).filter(SyncedFile.source_type == 'google_drive').all()
    
    print("=" * 60)
    print("Google Drive Files in Database:")
    print("=" * 60)
    
    folder_files = []
    regular_files = []
    
    for f in files:
        if '/' in f.file_name or '\\' in f.file_name:
            folder_files.append(f)
            print(f"[FOLDER FILE] ID: {f.file_id[:8]}... Name: '{f.file_name}'")
        else:
            regular_files.append(f)
            print(f"[REGULAR FILE] ID: {f.file_id[:8]}... Name: '{f.file_name}'")
    
    print(f"\nTotal: {len(files)} files")
    print(f"  - In folders: {len(folder_files)}")
    print(f"  - Regular: {len(regular_files)}")
    
    # Check MinIO storage
    print("\n" + "=" * 60)
    print("MinIO Storage Check:")
    print("=" * 60)
    
    # List all objects in MinIO
    objects = list(minio_client.list_objects("documents", recursive=True))
    
    # Group by user
    user_files = {}
    for obj in objects:
        parts = obj.object_name.split('/')
        if len(parts) >= 2:
            user = parts[0]
            if user not in user_files:
                user_files[user] = []
            user_files[user].append(obj.object_name)
    
    for user, files in user_files.items():
        print(f"\nUser: {user}")
        for file_path in files[:5]:  # Show first 5 files
            print(f"  - {file_path}")
        if len(files) > 5:
            print(f"  ... and {len(files) - 5} more files")
    
    # Check specific folder file
    if folder_files:
        print("\n" + "=" * 60)
        print("Checking first folder file in MinIO:")
        print("=" * 60)
        
        test_file = folder_files[0]
        print(f"Looking for: '{test_file.file_name}'")
        print(f"User: {test_file.user_email}")
        print(f"File ID: {test_file.file_id}")
        
        # Try different possible paths
        possible_paths = [
            f"{test_file.user_email}/{test_file.file_name}",
            f"{test_file.user_email}/google_drive/{test_file.file_name}",
            f"{test_file.user_email}/{test_file.file_name.replace('/', '_')}",
            f"{test_file.user_email}/google_drive/{test_file.file_name.replace('/', '_')}",
        ]
        
        print("\nTrying paths:")
        for path in possible_paths:
            try:
                minio_client.stat_object("documents", path)
                print(f"  ✓ FOUND: {path}")
            except:
                print(f"  ✗ NOT FOUND: {path}")
                
finally:
    db.close()