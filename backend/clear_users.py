"""
Clear Users Table
Quick script to clear only the users and related tables
"""

import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

def clear_users():
    """Clear users and related authentication tables"""
    try:
        conn = psycopg2.connect(
            dbname=os.getenv("POSTGRES_DB"),
            user=os.getenv("POSTGRES_USER"),
            password=os.getenv("POSTGRES_PASSWORD"),
            host=os.getenv("POSTGRES_HOST", "localhost")
        )
        cur = conn.cursor()
        
        print("Clearing user-related data...")
        
        # Disable foreign key checks
        cur.execute("SET session_replication_role = 'replica';")
        
        # Clear tables in order (dependent tables first)
        tables_to_clear = [
            'share_comments',
            'share_access_logs',
            'share_links',
            'password_reset_tokens',
            'email_verification_tokens',
            'connectors',
            'chat_citations',
            'chat_messages',
            'focus_sessions',
            'chat_sessions',
            'users'
        ]
        
        for table in tables_to_clear:
            try:
                cur.execute(f"TRUNCATE TABLE {table} CASCADE")
                print(f"  ✓ Cleared: {table}")
            except Exception as e:
                print(f"  ✗ Error clearing {table}: {e}")
                # Try DELETE if TRUNCATE fails
                try:
                    cur.execute(f"DELETE FROM {table}")
                    print(f"  ✓ Cleared (using DELETE): {table}")
                except:
                    pass
        
        # Re-enable foreign key checks
        cur.execute("SET session_replication_role = 'origin';")
        
        conn.commit()
        cur.close()
        conn.close()
        
        print("\n✅ User data cleared successfully!")
        print("You can now create new accounts.")
        
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    response = input("This will delete ALL user accounts. Type 'YES' to confirm: ")
    if response == 'YES':
        clear_users()
    else:
        print("Cancelled.")