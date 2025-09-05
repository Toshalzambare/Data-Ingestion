"""
Data Cleanup Scripts for the Data Ingestion System
Script 1: Complete System Cleanup - Removes ALL data
Script 2: User Data Cleanup - Keeps user profiles and passwords
"""

import os
import sys
from typing import Optional
from minio import Minio
from minio.error import S3Error
from qdrant_client import QdrantClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
import argparse
from dotenv import load_dotenv
import logging

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:sa123@localhost/KnowledgeDB")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# MinIO configuration
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "knowledge-base")
MINIO_USE_SSL = os.getenv("MINIO_USE_SSL", "false").lower() == "true"

# Qdrant configuration
QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6333"))
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "knowledge_base")


def cleanup_minio(complete: bool = True):
    """
    Clean up MinIO storage
    Args:
        complete: If True, deletes all objects. If False, only deletes non-system objects.
    """
    try:
        logger.info("Connecting to MinIO...")
        minio_client = Minio(
            MINIO_ENDPOINT,
            access_key=MINIO_ACCESS_KEY,
            secret_key=MINIO_SECRET_KEY,
            secure=MINIO_USE_SSL
        )
        
        # Check if bucket exists
        if not minio_client.bucket_exists(MINIO_BUCKET):
            logger.warning(f"Bucket {MINIO_BUCKET} does not exist")
            return
        
        # List and delete all objects
        objects = minio_client.list_objects(MINIO_BUCKET, recursive=True)
        deleted_count = 0
        
        for obj in objects:
            try:
                minio_client.remove_object(MINIO_BUCKET, obj.object_name)
                deleted_count += 1
                if deleted_count % 100 == 0:
                    logger.info(f"Deleted {deleted_count} objects from MinIO...")
            except Exception as e:
                logger.error(f"Failed to delete {obj.object_name}: {e}")
        
        logger.info(f"Successfully deleted {deleted_count} objects from MinIO")
        
    except S3Error as e:
        logger.error(f"MinIO S3 error: {e}")
    except Exception as e:
        logger.error(f"MinIO cleanup failed: {e}")


def cleanup_qdrant(complete: bool = True):
    """
    Clean up Qdrant vector database
    Args:
        complete: If True, deletes entire collection. If False, only deletes user vectors.
    """
    try:
        logger.info("Connecting to Qdrant...")
        qdrant_client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)
        
        # Check if collection exists
        collections = qdrant_client.get_collections()
        collection_names = [col.name for col in collections.collections]
        
        if QDRANT_COLLECTION not in collection_names:
            logger.warning(f"Collection {QDRANT_COLLECTION} does not exist")
            return
        
        if complete:
            # Delete entire collection
            qdrant_client.delete_collection(collection_name=QDRANT_COLLECTION)
            logger.info(f"Successfully deleted collection {QDRANT_COLLECTION}")
            
            # Recreate empty collection with same configuration
            qdrant_client.create_collection(
                collection_name=QDRANT_COLLECTION,
                vectors_config={
                    "size": 1536,  # OpenAI embedding size
                    "distance": "Cosine"
                }
            )
            logger.info(f"Recreated empty collection {QDRANT_COLLECTION}")
        else:
            # For user-specific cleanup, we'd need to filter by user metadata
            # This would require tracking user_email in vector metadata
            logger.info("User-specific Qdrant cleanup requires metadata filtering (not implemented)")
            
    except Exception as e:
        logger.error(f"Qdrant cleanup failed: {e}")


def complete_system_cleanup():
    """
    Complete system cleanup - removes ALL data from database, MinIO, and Qdrant
    WARNING: This will delete ALL data including user accounts!
    """
    logger.warning("=" * 60)
    logger.warning("COMPLETE SYSTEM CLEANUP - THIS WILL DELETE ALL DATA!")
    logger.warning("=" * 60)
    
    response = input("Are you ABSOLUTELY sure? Type 'DELETE ALL' to confirm: ")
    if response != "DELETE ALL":
        logger.info("Cleanup cancelled")
        return
    
    db = SessionLocal()
    try:
        logger.info("Starting complete system cleanup...")
        
        # Delete all data from tables (in order to respect foreign keys)
        tables_to_clear = [
            "chat_citations",
            "chat_messages",
            "focus_sessions",
            "chat_sessions",
            "search_history",
            "processed_files",
            "gmail_attachments",
            "emails",
            "synced_drive_files",
            "onedrive_files",
            "file_processing_tasks",
            "processing_rules",
            "users"
        ]
        
        for table in tables_to_clear:
            try:
                result = db.execute(text(f"DELETE FROM {table}"))
                db.commit()
                logger.info(f"Cleared table {table}: {result.rowcount} rows deleted")
            except Exception as e:
                logger.error(f"Failed to clear table {table}: {e}")
                db.rollback()
        
        # Clean MinIO
        logger.info("Cleaning MinIO storage...")
        cleanup_minio(complete=True)
        
        # Clean Qdrant
        logger.info("Cleaning Qdrant vectors...")
        cleanup_qdrant(complete=True)
        
        logger.info("=" * 60)
        logger.info("COMPLETE SYSTEM CLEANUP FINISHED")
        logger.info("All data has been removed from the system")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"System cleanup failed: {e}")
        db.rollback()
    finally:
        db.close()


def user_data_cleanup():
    """
    User data cleanup - removes all user data EXCEPT profiles and passwords
    Keeps: users table (profiles and passwords)
    Deletes: All other user-related data
    """
    logger.warning("=" * 60)
    logger.warning("USER DATA CLEANUP - Keeping user profiles only")
    logger.warning("=" * 60)
    
    response = input("Are you sure you want to delete all user data except profiles? Type 'YES' to confirm: ")
    if response != "YES":
        logger.info("Cleanup cancelled")
        return
    
    db = SessionLocal()
    try:
        logger.info("Starting user data cleanup...")
        
        # Get all user emails for reference
        users = db.execute(text("SELECT email FROM users")).fetchall()
        logger.info(f"Found {len(users)} users in the system")
        
        # Delete user data from tables (keeping users table intact)
        tables_to_clear = [
            ("chat_citations", "CASCADE through messages"),
            ("chat_messages", "CASCADE from sessions"),
            ("focus_sessions", "User focus sessions"),
            ("chat_sessions", "User chat sessions"),
            ("search_history", "User search history"),
            ("processed_files", "User processed files"),
            ("gmail_attachments", "User Gmail attachments"),
            ("emails", "User synced emails"),
            ("synced_drive_files", "User Google Drive files"),
            ("onedrive_files", "User OneDrive files"),
            ("file_processing_tasks", "File processing tasks"),
            ("processing_rules", "User processing rules")
        ]
        
        total_deleted = 0
        for table, description in tables_to_clear:
            try:
                result = db.execute(text(f"DELETE FROM {table}"))
                db.commit()
                count = result.rowcount
                total_deleted += count
                if count > 0:
                    logger.info(f"Cleared {table} ({description}): {count} rows deleted")
            except Exception as e:
                logger.error(f"Failed to clear table {table}: {e}")
                db.rollback()
        
        # Clean MinIO (all user files)
        logger.info("Cleaning all user files from MinIO...")
        cleanup_minio(complete=True)
        
        # Clean Qdrant (all user vectors)
        logger.info("Cleaning all user vectors from Qdrant...")
        cleanup_qdrant(complete=True)
        
        # Log summary
        logger.info("=" * 60)
        logger.info("USER DATA CLEANUP COMPLETED")
        logger.info(f"Total database records deleted: {total_deleted}")
        logger.info(f"User profiles preserved: {len(users)}")
        logger.info("Users can log in with their existing credentials")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"User data cleanup failed: {e}")
        db.rollback()
    finally:
        db.close()


def selective_user_cleanup(user_email: Optional[str] = None):
    """
    Selective user cleanup - removes data for specific user(s)
    Args:
        user_email: Email of specific user to clean up. If None, prompts for selection.
    """
    db = SessionLocal()
    try:
        if not user_email:
            # Show all users and let admin select
            users = db.execute(text("SELECT email, full_name, created_at FROM users ORDER BY email")).fetchall()
            if not users:
                logger.info("No users found in the system")
                return
            
            logger.info("\nAvailable users:")
            for i, user in enumerate(users, 1):
                logger.info(f"{i}. {user.email} - {user.full_name} (joined: {user.created_at})")
            
            selection = input("\nEnter user number to clean (or 'ALL' for all users): ")
            if selection.upper() == 'ALL':
                user_email = None
            else:
                try:
                    idx = int(selection) - 1
                    user_email = users[idx].email
                except (ValueError, IndexError):
                    logger.error("Invalid selection")
                    return
        
        if user_email:
            logger.warning(f"Cleaning data for user: {user_email}")
        else:
            logger.warning("Cleaning data for ALL users (keeping profiles)")
        
        response = input("Confirm? Type 'YES': ")
        if response != "YES":
            logger.info("Cleanup cancelled")
            return
        
        # Build WHERE clause
        where_clause = f" WHERE user_email = '{user_email}'" if user_email else ""
        session_where = f" WHERE chat_sessions.user_email = '{user_email}'" if user_email else ""
        
        # Delete user data
        cleanup_queries = [
            (f"DELETE FROM chat_citations WHERE message_id IN (SELECT id FROM chat_messages WHERE session_id IN (SELECT id FROM chat_sessions{session_where}))", "Citations"),
            (f"DELETE FROM chat_messages WHERE session_id IN (SELECT id FROM chat_sessions{session_where})", "Messages"),
            (f"DELETE FROM focus_sessions WHERE chat_session_id IN (SELECT id FROM chat_sessions{session_where})", "Focus sessions"),
            (f"DELETE FROM chat_sessions{where_clause}", "Chat sessions"),
            (f"DELETE FROM search_history{where_clause}", "Search history"),
            (f"DELETE FROM processed_files{where_clause}", "Processed files"),
            (f"DELETE FROM gmail_attachments WHERE email_id IN (SELECT id FROM emails{where_clause})", "Gmail attachments"),
            (f"DELETE FROM emails{where_clause}", "Emails"),
            (f"DELETE FROM synced_drive_files{where_clause}", "Drive files"),
            (f"DELETE FROM onedrive_files{where_clause}", "OneDrive files"),
            (f"DELETE FROM file_processing_tasks{where_clause}", "Processing tasks"),
            (f"DELETE FROM processing_rules{where_clause}", "Processing rules")
        ]
        
        total_deleted = 0
        for query, description in cleanup_queries:
            try:
                result = db.execute(text(query))
                db.commit()
                if result.rowcount > 0:
                    logger.info(f"Deleted {description}: {result.rowcount} rows")
                    total_deleted += result.rowcount
            except Exception as e:
                logger.error(f"Failed to delete {description}: {e}")
                db.rollback()
        
        logger.info(f"Total records deleted: {total_deleted}")
        
        if user_email:
            logger.info(f"Successfully cleaned data for user: {user_email}")
        else:
            logger.info("Successfully cleaned data for all users (profiles preserved)")
        
    except Exception as e:
        logger.error(f"Selective user cleanup failed: {e}")
        db.rollback()
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="Data Cleanup Scripts")
    parser.add_argument(
        '--mode',
        choices=['complete', 'users', 'selective'],
        required=True,
        help='Cleanup mode: complete (delete ALL), users (keep profiles), selective (specific user)'
    )
    parser.add_argument(
        '--email',
        type=str,
        help='User email for selective cleanup mode'
    )
    
    args = parser.parse_args()
    
    if args.mode == 'complete':
        complete_system_cleanup()
    elif args.mode == 'users':
        user_data_cleanup()
    elif args.mode == 'selective':
        selective_user_cleanup(args.email)


if __name__ == "__main__":
    main()