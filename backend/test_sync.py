#!/usr/bin/env python
"""
Test script to debug sync_selection_task
"""
import os
import sys
from celery import Celery
from database import SessionLocal
from models import User, SyncedFile

# Setup Celery
celery_app = Celery('tasks', broker='redis://localhost:6379/0', backend='redis://localhost:6379/0')

def test_user_status(email):
    """Check user status in database"""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if user:
            print(f"User found: {user.email}")
            print(f"Sync status: {user.sync_status}")
            
            # Count synced files
            synced_count = db.query(SyncedFile).filter(SyncedFile.user_email == email).count()
            print(f"Synced files: {synced_count}")
            
            # Reset status if stuck
            if user.sync_status == 'syncing':
                print("WARNING: User sync status is stuck at 'syncing'. Resetting to 'idle'...")
                user.sync_status = 'idle'
                db.commit()
                print("Status reset successfully.")
            
            return True
        else:
            print(f"User {email} not found in database")
            return False
    finally:
        db.close()

def test_celery_connection():
    """Test if Celery is connected and working"""
    try:
        # Test connection
        inspect = celery_app.control.inspect()
        stats = inspect.stats()
        
        if stats:
            print("Celery workers found:")
            for worker, info in stats.items():
                print(f"  - {worker}")
        else:
            print("ERROR: No Celery workers found! Make sure Celery is running.")
            return False
        
        # Check active tasks
        active = inspect.active()
        if active:
            print("\nActive tasks:")
            for worker, tasks in active.items():
                print(f"  Worker {worker}: {len(tasks)} active tasks")
                for task in tasks[:3]:  # Show first 3
                    print(f"    - {task.get('name', 'Unknown')}: {task.get('id', 'no-id')}")
        else:
            print("\nNo active tasks")
        
        return True
    except Exception as e:
        print(f"ERROR connecting to Celery: {e}")
        return False

def test_redis_connection():
    """Test Redis connection"""
    try:
        import redis
        r = redis.Redis(host='localhost', port=6379, db=0)
        r.ping()
        print("Redis connection: OK")
        
        # Check for any progress channels
        channels = r.pubsub_channels("progress:*")
        if channels:
            print(f"Active progress channels: {channels}")
        
        return True
    except Exception as e:
        print(f"ERROR connecting to Redis: {e}")
        return False

if __name__ == "__main__":
    print("=" * 50)
    print("SYNC TASK DEBUGGING TOOL")
    print("=" * 50)
    
    # Get user email from command line or use default
    user_email = sys.argv[1] if len(sys.argv) > 1 else None
    
    if not user_email:
        print("Usage: python test_sync.py <user_email>")
        print("Example: python test_sync.py user@example.com")
        sys.exit(1)
    
    print(f"\nTesting for user: {user_email}\n")
    
    # Run tests
    print("1. Testing Database Connection...")
    if not test_user_status(user_email):
        print("   Failed - User not found")
        sys.exit(1)
    print("   ✓ Database OK\n")
    
    print("2. Testing Redis Connection...")
    if not test_redis_connection():
        print("   Failed - Redis not available")
        sys.exit(1)
    print("   ✓ Redis OK\n")
    
    print("3. Testing Celery Workers...")
    if not test_celery_connection():
        print("   Failed - Celery workers not running")
        print("\n   To start Celery, run:")
        print("   celery -A celery_worker worker --loglevel=info --pool=gevent")
        sys.exit(1)
    print("   ✓ Celery OK\n")
    
    print("=" * 50)
    print("All systems operational!")
    print("=" * 50)