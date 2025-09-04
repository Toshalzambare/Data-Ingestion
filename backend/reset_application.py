"""
Reset Application Data Script
This script clears all data from the application while preserving database structure.
WARNING: This will delete ALL user data, files, and vectors!
"""

import os
import sys
import psycopg2
from minio import Minio
from minio.error import S3Error
import qdrant_client
from qdrant_client.http import models
from dotenv import load_dotenv
import redis
from datetime import datetime

load_dotenv()

# Color codes for terminal output
RED = '\033[91m'
GREEN = '\033[92m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
RESET = '\033[0m'

def print_warning():
    """Display warning message"""
    print(f"\n{RED}{'='*60}")
    print("⚠️  WARNING: COMPLETE DATA RESET ⚠️")
    print('='*60)
    print(f"{RESET}")
    print(f"{YELLOW}This script will DELETE ALL DATA from:")
    print("  • PostgreSQL database (all tables)")
    print("  • Qdrant vector database (all collections)")
    print("  • MinIO object storage (all buckets)")
    print("  • Redis cache")
    print(f"\nDatabase structure will be preserved.{RESET}")
    print(f"{RED}{'='*60}{RESET}\n")

def confirm_reset():
    """Get user confirmation"""
    response = input(f"{YELLOW}Are you sure you want to reset ALL application data? Type 'RESET' to confirm: {RESET}")
    if response != 'RESET':
        print(f"{GREEN}Reset cancelled. No data was deleted.{RESET}")
        sys.exit(0)
    
    response = input(f"{RED}This action cannot be undone. Type 'DELETE ALL' to proceed: {RESET}")
    if response != 'DELETE ALL':
        print(f"{GREEN}Reset cancelled. No data was deleted.{RESET}")
        sys.exit(0)

def reset_postgresql():
    """Clear all data from PostgreSQL tables"""
    print(f"\n{BLUE}[1/4] Resetting PostgreSQL database...{RESET}")
    
    try:
        conn = psycopg2.connect(
            dbname=os.getenv("POSTGRES_DB"),
            user=os.getenv("POSTGRES_USER"),
            password=os.getenv("POSTGRES_PASSWORD"),
            host=os.getenv("POSTGRES_HOST", "localhost")
        )
        cur = conn.cursor()
        
        # Get all tables
        cur.execute("""
            SELECT tablename FROM pg_tables 
            WHERE schemaname = 'public' 
            AND tablename NOT LIKE 'alembic%'
            ORDER BY tablename
        """)
        tables = cur.fetchall()
        
        # Disable foreign key checks temporarily
        cur.execute("SET session_replication_role = 'replica';")
        
        # Clear each table
        for table in tables:
            table_name = table[0]
            try:
                # Use TRUNCATE for faster deletion and to reset sequences
                cur.execute(f"TRUNCATE TABLE {table_name} CASCADE")
                print(f"  ✓ Cleared table: {table_name}")
            except Exception as e:
                print(f"  ✗ Error clearing {table_name}: {e}")
                conn.rollback()
        
        # Re-enable foreign key checks
        cur.execute("SET session_replication_role = 'origin';")
        
        # Reset sequences
        cur.execute("""
            SELECT sequence_name FROM information_schema.sequences 
            WHERE sequence_schema = 'public'
        """)
        sequences = cur.fetchall()
        
        for seq in sequences:
            seq_name = seq[0]
            try:
                cur.execute(f"ALTER SEQUENCE {seq_name} RESTART WITH 1")
                print(f"  ✓ Reset sequence: {seq_name}")
            except Exception as e:
                print(f"  ✗ Error resetting sequence {seq_name}: {e}")
        
        conn.commit()
        cur.close()
        conn.close()
        
        print(f"{GREEN}  ✅ PostgreSQL reset complete!{RESET}")
        
    except Exception as e:
        print(f"{RED}  ❌ PostgreSQL reset failed: {e}{RESET}")
        return False
    
    return True

def reset_qdrant():
    """Clear all collections from Qdrant"""
    print(f"\n{BLUE}[2/4] Resetting Qdrant vector database...{RESET}")
    
    try:
        client = qdrant_client.QdrantClient(
            host=os.getenv("QDRANT_HOST", "localhost"),
            port=int(os.getenv("QDRANT_PORT", 6333))
        )
        
        # Get all collections
        collections = client.get_collections()
        
        # Delete each collection
        for collection in collections.collections:
            collection_name = collection.name
            try:
                client.delete_collection(collection_name)
                print(f"  ✓ Deleted collection: {collection_name}")
            except Exception as e:
                print(f"  ✗ Error deleting {collection_name}: {e}")
        
        # Recreate default collections
        default_collections = [
            ("sources_text", 384),  # all-MiniLM-L6-v2 embedding size
            ("sources_media", 512)  # CLIP embedding size
        ]
        
        for collection_name, vector_size in default_collections:
            try:
                client.create_collection(
                    collection_name=collection_name,
                    vectors_config=models.VectorParams(
                        size=vector_size,
                        distance=models.Distance.COSINE
                    )
                )
                print(f"  ✓ Recreated collection: {collection_name}")
            except Exception as e:
                print(f"  ✗ Error creating {collection_name}: {e}")
        
        print(f"{GREEN}  ✅ Qdrant reset complete!{RESET}")
        
    except Exception as e:
        print(f"{RED}  ❌ Qdrant reset failed: {e}{RESET}")
        return False
    
    return True

def reset_minio():
    """Clear all buckets from MinIO"""
    print(f"\n{BLUE}[3/4] Resetting MinIO object storage...{RESET}")
    
    try:
        client = Minio(
            os.getenv("MINIO_ENDPOINT", "localhost:9000"),
            access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
            secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
            secure=False
        )
        
        # Get all buckets
        buckets = client.list_buckets()
        
        for bucket in buckets:
            bucket_name = bucket.name
            try:
                # List and delete all objects in the bucket
                objects = client.list_objects(bucket_name, recursive=True)
                
                # Delete objects
                object_count = 0
                for obj in objects:
                    client.remove_object(bucket_name, obj.object_name)
                    object_count += 1
                
                print(f"  ✓ Cleared {object_count} objects from bucket: {bucket_name}")
                
                # Optionally delete the bucket itself
                # client.remove_bucket(bucket_name)
                # print(f"  ✓ Deleted bucket: {bucket_name}")
                
            except Exception as e:
                print(f"  ✗ Error clearing {bucket_name}: {e}")
        
        # Ensure default buckets exist
        default_buckets = ["knowledge-hub-media", "knowledge-hub-docs"]
        for bucket_name in default_buckets:
            try:
                if not client.bucket_exists(bucket_name):
                    client.make_bucket(bucket_name)
                    print(f"  ✓ Created bucket: {bucket_name}")
            except Exception as e:
                print(f"  ✗ Error creating bucket {bucket_name}: {e}")
        
        print(f"{GREEN}  ✅ MinIO reset complete!{RESET}")
        
    except Exception as e:
        print(f"{RED}  ❌ MinIO reset failed: {e}{RESET}")
        return False
    
    return True

def reset_redis():
    """Clear all data from Redis"""
    print(f"\n{BLUE}[4/4] Resetting Redis cache...{RESET}")
    
    try:
        r = redis.from_url(
            os.getenv("REDIS_URL", "redis://localhost:6379"),
            encoding="utf-8",
            decode_responses=True
        )
        
        # Get database info before flush
        info = r.info('keyspace')
        
        # Flush all data
        r.flushall()
        
        print(f"  ✓ Cleared all Redis data")
        print(f"{GREEN}  ✅ Redis reset complete!{RESET}")
        
    except Exception as e:
        print(f"{RED}  ❌ Redis reset failed: {e}{RESET}")
        return False
    
    return True

def create_backup_info():
    """Create a backup information file"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = f"reset_log_{timestamp}.txt"
    
    with open(backup_file, 'w') as f:
        f.write(f"Application Reset Log\n")
        f.write(f"{'='*50}\n")
        f.write(f"Timestamp: {datetime.now().isoformat()}\n")
        f.write(f"User: {os.getenv('USER', 'unknown')}\n")
        f.write(f"Database: {os.getenv('POSTGRES_DB')}\n")
        f.write(f"{'='*50}\n")
        f.write(f"All data was cleared from:\n")
        f.write(f"- PostgreSQL\n")
        f.write(f"- Qdrant\n")
        f.write(f"- MinIO\n")
        f.write(f"- Redis\n")
    
    return backup_file

def main():
    """Main reset function"""
    print_warning()
    confirm_reset()
    
    print(f"\n{YELLOW}Starting reset process...{RESET}")
    
    # Create backup log
    log_file = create_backup_info()
    print(f"{BLUE}Created reset log: {log_file}{RESET}")
    
    # Perform reset
    success = True
    
    # Reset each component
    if not reset_postgresql():
        success = False
    
    if not reset_qdrant():
        success = False
    
    if not reset_minio():
        success = False
    
    if not reset_redis():
        success = False
    
    # Final status
    print(f"\n{'='*60}")
    if success:
        print(f"{GREEN}🎉 APPLICATION RESET COMPLETE! 🎉{RESET}")
        print(f"{GREEN}All data has been cleared successfully.{RESET}")
        print(f"{YELLOW}You can now start fresh with a clean application.{RESET}")
    else:
        print(f"{RED}⚠️  RESET COMPLETED WITH ERRORS ⚠️{RESET}")
        print(f"{YELLOW}Some components may not have been fully reset.{RESET}")
        print(f"{YELLOW}Check the error messages above for details.{RESET}")
    print(f"{'='*60}\n")
    
    print(f"{BLUE}Next steps:{RESET}")
    print(f"1. Restart the backend: {GREEN}uvicorn main:app --reload{RESET}")
    print(f"2. Restart the frontend: {GREEN}npm start{RESET}")
    print(f"3. Create a new account or login with Google")
    print(f"\n{YELLOW}Reset log saved to: {log_file}{RESET}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{YELLOW}Reset cancelled by user.{RESET}")
        sys.exit(0)
    except Exception as e:
        print(f"\n{RED}Unexpected error: {e}{RESET}")
        sys.exit(1)