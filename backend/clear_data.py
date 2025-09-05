import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from qdrant_client import QdrantClient, models
from minio import Minio
from minio.deleteobjects import DeleteObject
from models import Base
from database import engine

# --- IMPORTANT: Ensure this script can find your models ---
# This assumes the script is in the 'backend' directory with your other files.
from models import User, IngestionRule
from ingest import TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME
from models import SyncedFile, PendingUpdate

# Load environment variables from .env file
print("Loading environment variables...")
load_dotenv()

# --- Database Configurations ---
# PostgreSQL
POSTGRES_USER = os.getenv("POSTGRES_USER")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")
POSTGRES_DB = os.getenv("POSTGRES_DB")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
DATABASE_URL = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:5432/{POSTGRES_DB}?sslmode=disable"

# Qdrant
QDRANT_URL = "http://localhost:6333"

# MinIO
MINIO_URL = "localhost:9000"
MINIO_ACCESS_KEY = "minioadmin"
MINIO_SECRET_KEY = "minioadmin"
MINIO_BUCKET_NAME = "documents"

# --- Main Functions ---

def clear_postgresql():
    """
    Deletes all data from all tables by dropping and then recreating them.
    """
    print("--- ⚠️  RESETTING POSTGRESQL DATABASE ---")
    try:
        print("Dropping all tables...")
        # This command tells SQLAlchemy to delete all tables it knows about.
        Base.metadata.drop_all(bind=engine)
        print("✅ All tables dropped successfully.")

        print("Recreating all tables...")
        # This command tells SQLAlchemy to create all tables based on your models.
        Base.metadata.create_all(bind=engine)
        print("✅ All tables recreated successfully.")
        print("🎉 Database has been reset to a clean state.")

    except Exception as e:
        print(f"❌ Error resetting PostgreSQL database: {e}")


def clear_qdrant():
    """Deletes and recreates the Qdrant collections."""
    print("--- Clearing Qdrant data ---")
    try:
        client = QdrantClient(url=QDRANT_URL)
        
        # Delete existing collections
        client.delete_collection(collection_name=TEXT_COLLECTION_NAME)
        client.delete_collection(collection_name=MEDIA_COLLECTION_NAME)
        print("Collections deleted.")

        # Recreate collections with correct vector parameters
        # all-MiniLM-L6-v2 has a vector size of 384
        client.recreate_collection(
            collection_name=TEXT_COLLECTION_NAME,
            vectors_config=models.VectorParams(size=384, distance=models.Distance.COSINE),
        )
        # CLIP models have a vector size of 512
        client.recreate_collection(
            collection_name=MEDIA_COLLECTION_NAME,
            vectors_config=models.VectorParams(size=512, distance=models.Distance.COSINE),
        )
        print(f"✅ Successfully recreated collections: '{TEXT_COLLECTION_NAME}' and '{MEDIA_COLLECTION_NAME}'.")

    except Exception as e:
        print(f"❌ Error clearing Qdrant. It might be because the collections didn't exist, which is okay. Details: {e}")

def clear_minio():
    """Deletes all objects from the MinIO bucket."""
    print("--- Clearing MinIO data ---")
    try:
        client = Minio(MINIO_URL, access_key=MINIO_ACCESS_KEY, secret_key=MINIO_SECRET_KEY, secure=False)
        
        # List all objects recursively
        objects_to_delete = client.list_objects(MINIO_BUCKET_NAME, recursive=True)
        delete_object_list = [DeleteObject(obj.object_name) for obj in objects_to_delete]

        if not delete_object_list:
            print("✅ MinIO bucket is already empty.")
            return

        # Perform bulk deletion
        errors = client.remove_objects(MINIO_BUCKET_NAME, delete_object_list)
        error_count = 0
        for error in errors:
            error_count += 1
            print("MinIO deletion error:", error)
        
        if error_count == 0:
            print(f"✅ Successfully deleted {len(delete_object_list)} objects from bucket '{MINIO_BUCKET_NAME}'.")
        else:
            print(f"❌ Completed MinIO deletion with {error_count} errors.")
            
    except Exception as e:
        print(f"❌ Error clearing MinIO: {e}")


def cleanup_cancelled_sync(user_email: str, file_ids: list = None):
    """
    Cleans up all data for cancelled sync operations for a specific user.
    If file_ids is provided, only those files are cleaned up.
    Otherwise, all incomplete files for the user are cleaned.
    """
    print(f"--- Cleaning up cancelled sync for user: {user_email} ---")
    
    try:
        # Connect to databases
        from database import SessionLocal
        db = SessionLocal()
        qdrant_client = QdrantClient(url=QDRANT_URL)
        minio_client = Minio(MINIO_URL, access_key=MINIO_ACCESS_KEY, secret_key=MINIO_SECRET_KEY, secure=False)
        
        # If no specific files provided, find all synced files
        if not file_ids:
            synced_files = db.query(SyncedFile).filter(SyncedFile.user_email == user_email).all()
            file_ids = [f.file_id for f in synced_files]
            file_names = {f.file_id: f.file_name for f in synced_files}
        else:
            # Get file names for provided IDs
            synced_files = db.query(SyncedFile).filter(
                SyncedFile.user_email == user_email,
                SyncedFile.file_id.in_(file_ids)
            ).all()
            file_names = {f.file_id: f.file_name for f in synced_files}
        
        cleaned_count = 0
        
        for file_id in file_ids:
            file_name = file_names.get(file_id, "Unknown")
            
            # 1. Delete from Qdrant
            search_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="metadata.google_file_id",
                        match=models.MatchValue(value=file_id)
                    ),
                    models.FieldCondition(
                        key="metadata.user_email",
                        match=models.MatchValue(value=user_email)
                    )
                ]
            )
            
            for collection in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
                try:
                    qdrant_client.delete(
                        collection_name=collection,
                        points_selector=models.FilterSelector(filter=search_filter)
                    )
                except:
                    pass
            
            # 2. Delete from MinIO
            if file_name != "Unknown":
                # Try to delete from all possible paths (new structure and legacy)
                possible_paths = [
                    f"{user_email}/google_drive/{file_name}",
                    f"{user_email}/onedrive/{file_name}",
                    f"{user_email}/gmail/{file_name}",
                    f"{user_email}/manual_uploads/{file_name}",
                    f"{user_email}/{file_name}"  # Legacy path
                ]
                for minio_path in possible_paths:
                    try:
                        minio_client.remove_object(MINIO_BUCKET_NAME, minio_path)
                    except:
                        pass  # Continue trying other paths
            
            # 3. Delete from database
            db.query(SyncedFile).filter(
                SyncedFile.user_email == user_email,
                SyncedFile.file_id == file_id
            ).delete(synchronize_session=False)
            
            cleaned_count += 1
        
        # Also clear any pending updates for this user
        db.query(PendingUpdate).filter(
            PendingUpdate.user_email == user_email
        ).delete(synchronize_session=False)
        
        # Reset user sync status
        user = db.query(User).filter(User.email == user_email).first()
        if user:
            user.sync_status = 'idle'
        
        db.commit()
        db.close()
        
        print(f"✅ Successfully cleaned up {cleaned_count} files for user {user_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error during cleanup for user {user_email}: {e}")
        return False


if __name__ == "__main__":
    print("\n" + "="*50)
    print("⚠️  DATA WIPE SCRIPT ⚠️")
    print("This script will permanently delete all data from:")
    print("1. PostgreSQL (all users and rules)")
    print("2. Qdrant (all vector collections)")
    print("3. MinIO (all uploaded files and attachments)")
    print("="*50 + "\n")

    # Safety confirmation prompt
    confirmation = input("Type 'DELETE' to confirm you want to wipe all data: ")

    if confirmation == "DELETE":
        print("\nStarting data wipe process...")
        
        # REMOVED: The engine and session are no longer created here.
        # The functions now handle their own connections internally.
        
        # Run cleanup functions without any arguments
        clear_postgresql()
        clear_qdrant()
        clear_minio()
        
        # REMOVED: The db_session.close() is no longer needed.
        
        print("\nData wipe complete. Your application is now in a fresh state.")
    else:
        print("\nConfirmation not received. Aborting data wipe.")