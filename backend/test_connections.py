"""
Test script to verify Google Drive and OneDrive connections for a user
"""
from database import SessionLocal
from models import User, Connector
from sqlalchemy import text
import sys

def check_user_connections(email=None):
    db = SessionLocal()
    try:
        print("\n" + "="*60)
        print("CHECKING USER CONNECTIONS")
        print("="*60)
        
        # If no email provided, list all users
        if not email:
            users = db.query(User).all()
            print(f"\nFound {len(users)} users in database:")
            for user in users:
                print(f"  - {user.email} (ID: {user.id})")
            
            if users:
                email = input("\nEnter email to check (or press Enter to check all): ").strip()
        
        # Check specific user or all users
        if email:
            users_to_check = db.query(User).filter(User.email == email).all()
        else:
            users_to_check = db.query(User).all()
        
        for user in users_to_check:
            print(f"\n{'='*40}")
            print(f"USER: {user.email}")
            print(f"  ID: {user.id}")
            print(f"  Name: {user.name}")
            print(f"  Username: {user.username}")
            print(f"{'='*40}")
            
            # Check Google Drive connection
            print(f"\nGOOGLE DRIVE CONNECTION:")
            if user.encrypted_refresh_token:
                print(f"  [OK] Has Google refresh token")
                print(f"  - Token length: {len(user.encrypted_refresh_token)} bytes")
                
                # Check synced files
                synced_count = db.execute(
                    text("SELECT COUNT(*) FROM synced_files WHERE user_email = :email AND source_type = 'google_drive'"),
                    {"email": user.email}
                ).scalar()
                print(f"  - Synced files: {synced_count}")
                
                # Check pending updates
                updates_count = db.execute(
                    text("SELECT COUNT(*) FROM pending_updates WHERE user_email = :email AND source_type = 'google_drive'"),
                    {"email": user.email}
                ).scalar()
                print(f"  - Pending updates: {updates_count}")
                
                # Check channel ID for webhook
                if user.google_channel_id:
                    print(f"  - Webhook channel ID: {user.google_channel_id}")
                else:
                    print(f"  - No webhook channel configured")
                    
            else:
                print(f"  [NO] No Google Drive connected")
            
            # Check OneDrive connection
            print(f"\nONEDRIVE CONNECTION:")
            connector = db.query(Connector).filter(
                Connector.user_id == user.id,
                Connector.service_name == 'onedrive'
            ).first()
            
            if connector:
                print(f"  [OK] OneDrive connector found")
                if connector.encrypted_access_token:
                    print(f"  - Has access token")
                    print(f"  - Token length: {len(connector.encrypted_access_token)} bytes")
                else:
                    print(f"  - No access token")
                    
                if connector.encrypted_refresh_token:
                    print(f"  - Has refresh token")
                else:
                    print(f"  - No refresh token")
                    
                if connector.delta_token:
                    print(f"  - Has delta token: {connector.delta_token[:20]}...")
                else:
                    print(f"  - No delta token (initial sync needed)")
                    
                # Check synced files
                synced_count = db.execute(
                    text("SELECT COUNT(*) FROM synced_files WHERE user_email = :email AND source_type = 'onedrive'"),
                    {"email": user.email}
                ).scalar()
                print(f"  - Synced files: {synced_count}")
                
            else:
                print(f"  [NO] No OneDrive connected")
            
            # Check sync status
            print(f"\nSYNC STATUS:")
            print(f"  - Current status: {user.sync_status}")
            print(f"  - Initial sync complete: {user.is_initial_sync_complete}")
        
        print("\n" + "="*60)
        print("CHECK COMPLETE")
        print("="*60)
        
        # Test delta sync trigger
        if users_to_check and len(users_to_check) == 1:
            user = users_to_check[0]
            test_sync = input(f"\nDo you want to test trigger delta sync for {user.email}? (y/n): ").strip().lower()
            if test_sync == 'y':
                print("\nAttempting to trigger delta sync...")
                
                if user.encrypted_refresh_token:
                    from celery_worker import delta_drive_sync_task
                    print(f"Triggering Google Drive delta sync...")
                    task = delta_drive_sync_task.delay(user.email)
                    print(f"Task ID: {task.id}")
                
                if connector and connector.encrypted_access_token:
                    from celery_worker import delta_onedrive_sync_task  
                    print(f"Triggering OneDrive delta sync...")
                    task = delta_onedrive_sync_task.delay(user.id)
                    print(f"Task ID: {task.id}")
                    
                print("\nDelta sync tasks submitted. Check Celery worker logs for progress.")
                
    except Exception as e:
        print(f"Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    email = sys.argv[1] if len(sys.argv) > 1 else None
    check_user_connections(email)