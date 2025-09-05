from database import SessionLocal
from models import SyncedFile
from minio import Minio

minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)

db = SessionLocal()
try:
    # Check for test file in database
    files = db.query(SyncedFile).filter(SyncedFile.source_type == 'google_drive').all()
    print('=' * 60)
    print('Google Drive files in database:')
    print('=' * 60)
    for f in files:
        if 'test' in f.file_name.lower():
            print(f'  [TEST FILE] ID: {f.file_id}')
            print(f'              Name: "{f.file_name}"')
        else:
            print(f'  File ID: {f.file_id[:15]}... Name: "{f.file_name}"')
    
    print('\n' + '=' * 60)
    print('MinIO files:')
    print('=' * 60)
    
    # List all objects in MinIO
    objects = list(minio_client.list_objects("documents", recursive=True))
    for obj in objects:
        if 'test' in obj.object_name.lower() or 'google_drive' in obj.object_name:
            print(f'  {obj.object_name}')
            
finally:
    db.close()