"""
Check the Connector table entries for Google Drive
"""
from database import SessionLocal
from models import User, Connector
from sqlalchemy import text

db = SessionLocal()
try:
    print("\n" + "="*60)
    print("CHECKING GOOGLE DRIVE CONNECTIONS")
    print("="*60)
    
    # Check the old way (encrypted_refresh_token in users table)
    print("\nOLD METHOD (users.encrypted_refresh_token):")
    result = db.execute(text("""
        SELECT email, 
               encrypted_refresh_token IS NOT NULL as has_token,
               LENGTH(encrypted_refresh_token) as token_length
        FROM users
    """))
    for row in result:
        print(f"  User: {row[0]}")
        print(f"    Has token: {row[1]}")
        print(f"    Token length: {row[2] if row[2] else 0}")
    
    # Check the new way (Connector table)
    print("\nNEW METHOD (connectors table):")
    print("\nAll connectors:")
    connectors = db.query(Connector).all()
    for conn in connectors:
        user = db.query(User).filter(User.id == conn.user_id).first()
        print(f"  ID: {conn.id}")
        print(f"    User: {user.email if user else 'Unknown'} (ID: {conn.user_id})")
        print(f"    Service: {conn.service_name}")
        print(f"    Service email: {conn.service_email}")
        print(f"    Has access token: {bool(conn.encrypted_access_token)}")
        print(f"    Has refresh token: {bool(conn.encrypted_refresh_token)}")
        print(f"    Delta token: {conn.delta_token[:20] if conn.delta_token else None}")
        print(f"    Is active: {conn.is_active}")
        print()
    
    # Specifically check for Google Drive connectors
    print("\nGoogle Drive specific connectors:")
    gd_connectors = db.query(Connector).filter(
        Connector.service_name == 'google_drive'
    ).all()
    
    if gd_connectors:
        for conn in gd_connectors:
            user = db.query(User).filter(User.id == conn.user_id).first()
            print(f"  User: {user.email if user else 'Unknown'}")
            print(f"    Has tokens: Access={bool(conn.encrypted_access_token)}, Refresh={bool(conn.encrypted_refresh_token)}")
    else:
        print("  No Google Drive connectors found in connectors table")
    
    # Check for user 69legendt@gmail.com specifically
    print(f"\nSpecific check for 69legendt@gmail.com:")
    user = db.query(User).filter(User.email == '69legendt@gmail.com').first()
    if user:
        print(f"  User ID: {user.id}")
        print(f"  Old method token: {bool(user.encrypted_refresh_token)}")
        
        # Check all connectors for this user
        user_connectors = db.query(Connector).filter(Connector.user_id == user.id).all()
        print(f"  Connectors found: {len(user_connectors)}")
        for conn in user_connectors:
            print(f"    - {conn.service_name}: Active={conn.is_active}")
    
finally:
    db.close()