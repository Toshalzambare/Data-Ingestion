from database import SessionLocal
from models import SyncedFile

db = SessionLocal()
try:
    # Check if there are any files with path-like names
    files = db.query(SyncedFile).filter(SyncedFile.source_type == 'google_drive').all()
    for f in files:
        has_path = '/' in f.file_name or '\\' in f.file_name
        if has_path:
            print(f'Found file with path: {f.file_name}')
            print(f'  File ID: {f.file_id}')
        else:
            print(f'Regular file: {f.file_name}')
            print(f'  File ID: {f.file_id}')
finally:
    db.close()