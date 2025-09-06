"""Create a test user with verified email for testing purposes"""
from sqlalchemy.orm import Session
from database import SessionLocal, engine
from models import User
from security import get_password_hash
import sys

def create_verified_test_user():
    """Create a test user with verified email"""
    db = SessionLocal()
    
    try:
        # Check if test user already exists
        existing_user = db.query(User).filter(
            (User.email == "test@example.com") | 
            (User.username == "testuser")
        ).first()
        
        if existing_user:
            # Update existing user to be verified
            existing_user.email_verified = True
            existing_user.hashed_password = get_password_hash("TestPassword123!")
            db.commit()
            print(f"Updated existing test user: {existing_user.email}")
        else:
            # Create new test user
            test_user = User(
                email="test@example.com",
                username="testuser",
                name="Test User",
                hashed_password=get_password_hash("TestPassword123!"),
                email_verified=True  # Set as verified
            )
            
            db.add(test_user)
            db.commit()
            print("Created verified test user:")
            print(f"  Email: test@example.com")
            print(f"  Username: testuser")
            print(f"  Password: TestPassword123!")
            print(f"  Verified: True")
        
        return True
        
    except Exception as e:
        print(f"Error creating test user: {e}")
        db.rollback()
        return False
    finally:
        db.close()

if __name__ == "__main__":
    if create_verified_test_user():
        print("\nTest user ready for authentication testing!")
    else:
        print("\nFailed to create test user")
        sys.exit(1)