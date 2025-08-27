import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from qdrant_client import QdrantClient, models
from minio import Minio
from minio.deleteobjects import DeleteObject

# --- IMPORTANT: Ensure this script can find your models ---
# This assumes the script is in the 'backend' directory with your other files.
from models import User, IngestionRule
from ingest import TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME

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

def clear_postgresql(session):
    """Deletes all data from User and IngestionRule tables."""
    print("--- Clearing PostgreSQL data ---")
    try:
        num_users = session.query(User).delete()
        num_rules = session.query(IngestionRule).delete()
        session.commit()
        print(f"✅ Successfully deleted {num_users} users and {num_rules} rules.")
    except Exception as e:
        print(f"❌ Error clearing PostgreSQL: {e}")
        session.rollback()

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
        
        # Connect to PostgreSQL
        engine = create_engine(DATABASE_URL)
        Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        db_session = Session()

        # Run cleanup functions
        clear_postgresql(db_session)
        clear_qdrant()
        clear_minio()
        
        db_session.close()
        print("\nData wipe complete. Your application is now in a fresh state.")
    else:
        print("\nConfirmation not received. Aborting data wipe.")