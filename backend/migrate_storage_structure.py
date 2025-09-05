"""
Migration script to reorganize existing MinIO storage structure
from flat user folders to categorized subfolders.

Old structure: {user_email}/{file_name}
New structure: {user_email}/{source_type}/{file_name}

This script will:
1. List all existing objects in MinIO
2. Determine their source type from Qdrant metadata
3. Copy them to new categorized paths
4. Update Qdrant metadata with source_type
5. Delete old objects (optional)
"""

import os
from minio import Minio
from qdrant_client import QdrantClient
from qdrant_client.http import models as rest
from database import SessionLocal
from models import SyncedFile, User
import json

# Initialize clients
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
qdrant_client = QdrantClient(url="http://localhost:6333")
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"
BUCKET_NAME = "documents"

def get_source_type_from_metadata(user_email, file_name):
    """
    Query Qdrant to determine the source type of a file based on its metadata.
    """
    try:
        # Search in text collection first
        filter_query = rest.Filter(must=[
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
            rest.FieldCondition(key="metadata.file_name", match=rest.MatchValue(value=file_name))
        ])
        
        # Try text collection
        results = qdrant_client.scroll(
            collection_name=TEXT_COLLECTION_NAME,
            scroll_filter=filter_query,
            limit=1,
            with_payload=True
        )
        
        if results[0]:
            metadata = results[0][0].payload.get("metadata", {})
            # Check for existing source indicators
            if metadata.get("google_file_id"):
                return "google_drive"
            elif metadata.get("onedrive_file_id"):
                return "onedrive"
            elif metadata.get("parent_email_id"):
                return "gmail"
            elif metadata.get("source_type"):
                return metadata["source_type"]
            else:
                return "manual_uploads"
        
        # Try media collection if not found in text
        results = qdrant_client.scroll(
            collection_name=MEDIA_COLLECTION_NAME,
            scroll_filter=filter_query,
            limit=1,
            with_payload=True
        )
        
        if results[0]:
            metadata = results[0][0].payload.get("metadata", {})
            if metadata.get("google_file_id"):
                return "google_drive"
            elif metadata.get("onedrive_file_id"):
                return "onedrive"
            elif metadata.get("parent_email_id"):
                return "gmail"
            elif metadata.get("source_type"):
                return metadata["source_type"]
            else:
                return "manual_uploads"
                
    except Exception as e:
        print(f"Error getting metadata for {file_name}: {e}")
    
    # Check database for synced files
    db = SessionLocal()
    try:
        synced_file = db.query(SyncedFile).filter(
            SyncedFile.user_email == user_email,
            SyncedFile.file_name == file_name
        ).first()
        
        if synced_file:
            if synced_file.source_type == "google_drive":
                return "google_drive"
            elif synced_file.source_type == "onedrive":
                return "onedrive"
    finally:
        db.close()
    
    # Default to manual uploads if we can't determine
    return "manual_uploads"

def update_qdrant_metadata(user_email, file_name, source_type):
    """
    Update Qdrant vectors with source_type metadata.
    """
    try:
        filter_query = rest.Filter(must=[
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
            rest.FieldCondition(key="metadata.file_name", match=rest.MatchValue(value=file_name))
        ])
        
        # Update in both collections
        for collection_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
            # Get all points matching the filter
            results = qdrant_client.scroll(
                collection_name=collection_name,
                scroll_filter=filter_query,
                limit=100,
                with_payload=True
            )
            
            # Update each point with source_type
            for point in results[0]:
                if point.payload.get("metadata"):
                    point.payload["metadata"]["source_type"] = source_type
                    
                    # Update the point
                    qdrant_client.set_payload(
                        collection_name=collection_name,
                        payload=point.payload,
                        points=[point.id]
                    )
        
        print(f"Updated Qdrant metadata for {file_name} with source_type: {source_type}")
        
    except Exception as e:
        print(f"Error updating Qdrant metadata for {file_name}: {e}")

def migrate_storage_structure(dry_run=True):
    """
    Main migration function to reorganize MinIO storage.
    
    Args:
        dry_run: If True, only show what would be done without making changes
    """
    print(f"Starting storage migration {'(DRY RUN)' if dry_run else ''}")
    print("=" * 50)
    
    migration_count = 0
    error_count = 0
    
    try:
        # List all objects in the bucket
        objects = minio_client.list_objects(BUCKET_NAME, recursive=True)
        
        for obj in objects:
            try:
                object_name = obj.object_name
                parts = object_name.split('/')
                
                # Skip if already in new structure (has 3+ parts: user/source/file)
                if len(parts) >= 3:
                    print(f"Skipping {object_name} - already in new structure")
                    continue
                
                # Process objects in old structure (2 parts: user/file)
                if len(parts) == 2:
                    user_email = parts[0]
                    file_name = parts[1]
                    
                    # Determine source type
                    source_type = get_source_type_from_metadata(user_email, file_name)
                    
                    # New path
                    new_object_name = f"{user_email}/{source_type}/{file_name}"
                    
                    print(f"\nMigrating: {object_name}")
                    print(f"  -> New path: {new_object_name}")
                    print(f"  -> Source type: {source_type}")
                    
                    if not dry_run:
                        # Copy object to new location
                        copy_source = f"{BUCKET_NAME}/{object_name}"
                        minio_client.copy_object(
                            BUCKET_NAME,
                            new_object_name,
                            copy_source
                        )
                        
                        # Update Qdrant metadata
                        update_qdrant_metadata(user_email, file_name, source_type)
                        
                        # Delete old object (optional - uncomment if you want to delete)
                        # minio_client.remove_object(BUCKET_NAME, object_name)
                        
                        print(f"  ✓ Migration completed")
                    
                    migration_count += 1
                    
            except Exception as e:
                print(f"Error processing {obj.object_name}: {e}")
                error_count += 1
                continue
    
    except Exception as e:
        print(f"Error listing objects: {e}")
        return
    
    print("\n" + "=" * 50)
    print(f"Migration {'simulation' if dry_run else 'completed'}!")
    print(f"Files {'would be' if dry_run else ''} migrated: {migration_count}")
    print(f"Errors encountered: {error_count}")
    
    if dry_run:
        print("\nTo perform actual migration, run with dry_run=False")

def verify_migration():
    """
    Verify that the migration was successful by checking the new structure.
    """
    print("\nVerifying migration...")
    print("=" * 50)
    
    structure_counts = {
        "google_drive": 0,
        "onedrive": 0,
        "gmail": 0,
        "manual_uploads": 0,
        "unknown": 0
    }
    
    try:
        objects = minio_client.list_objects(BUCKET_NAME, recursive=True)
        
        for obj in objects:
            parts = obj.object_name.split('/')
            
            if len(parts) >= 3:
                source_type = parts[1]
                if source_type in structure_counts:
                    structure_counts[source_type] += 1
                else:
                    structure_counts["unknown"] += 1
            elif len(parts) == 2:
                print(f"Found unmigrated file: {obj.object_name}")
    
    except Exception as e:
        print(f"Error during verification: {e}")
        return
    
    print("\nNew structure summary:")
    for source, count in structure_counts.items():
        if count > 0:
            print(f"  {source}: {count} files")

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--execute":
        print("Executing migration...")
        migrate_storage_structure(dry_run=False)
        verify_migration()
    else:
        print("Running in dry-run mode...")
        migrate_storage_structure(dry_run=True)
        print("\nTo execute the migration, run:")
        print("  python migrate_storage_structure.py --execute")