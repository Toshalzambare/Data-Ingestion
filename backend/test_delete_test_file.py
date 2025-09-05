from ingest import delete_file_from_all_systems

# Test deletion for the Google Drive "test" file
user_email = "69legendt@gmail.com"
file_name = "test"  # Name as stored in database
google_file_id = "1olopjHkiM-V5O0BIPqPTzu1TeUqSepvFWGqETNbqYcE"

print("Testing deletion of Google Drive 'test' file...")
delete_file_from_all_systems(user_email, file_name, google_file_id=google_file_id)

print("\n" + "="*60)
print("Checking if file was deleted...")

from minio import Minio
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)

try:
    # Check if test.docx still exists
    minio_client.stat_object("documents", f"{user_email}/google_drive/test.docx")
    print("ERROR: File still exists in MinIO!")
except:
    print("SUCCESS: File was deleted from MinIO!")

from database import SessionLocal
from models import SyncedFile
db = SessionLocal()
try:
    file = db.query(SyncedFile).filter(
        SyncedFile.file_id == google_file_id
    ).first()
    if file:
        print("ERROR: File still exists in database!")
    else:
        print("SUCCESS: File was deleted from database!")
finally:
    db.close()