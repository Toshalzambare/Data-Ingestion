import requests
import time
import json

BASE_URL = "http://localhost:8000"

def test_registration():
    """Test user registration with correct schema"""
    unique_email = f"test_{int(time.time())}@example.com"
    unique_username = f"testuser_{int(time.time())}"
    
    # Correct registration payload
    registration_data = {
        "email": unique_email,
        "username": unique_username,
        "password": "TestPassword123!",
        "name": "Test User"
    }
    
    response = requests.post(
        f"{BASE_URL}/auth/register",
        json=registration_data
    )
    
    print(f"Registration Status: {response.status_code}")
    print(f"Registration Response: {response.text}")
    
    if response.status_code in [200, 201]:
        print("[OK] Registration successful!")
        return unique_email, unique_username, "TestPassword123!"
    else:
        print("[FAIL] Registration failed")
        return None, None, None

def test_login(username, password):
    """Test user login with correct schema"""
    # Correct login payload
    login_data = {
        "username_or_email": username,  # Changed from 'email' to 'username_or_email'
        "password": password
    }
    
    response = requests.post(
        f"{BASE_URL}/auth/login",
        json=login_data
    )
    
    print(f"\nLogin Status: {response.status_code}")
    print(f"Login Response: {response.text[:200]}...")
    
    if response.status_code == 200:
        print("[OK] Login successful!")
        # Extract token from cookies
        if 'session' in response.cookies:
            return response.cookies['session']
    else:
        print("[FAIL] Login failed")
    return None

def test_onedrive_endpoint():
    """Test OneDrive endpoint with correct path"""
    response = requests.get(f"{BASE_URL}/api/onedrive/files")
    print(f"\nOneDrive Files Status: {response.status_code}")
    
    if response.status_code == 404:
        print("[FAIL] OneDrive endpoint not found")
    elif response.status_code == 401:
        print("[OK] OneDrive endpoint found (requires auth)")
    else:
        print(f"OneDrive Response: {response.status_code}")

if __name__ == "__main__":
    print("Testing Authentication Fixes...")
    print("=" * 50)
    
    # Test registration
    email, username, password = test_registration()
    
    # Test login if registration succeeded
    if username:
        token = test_login(username, password)
    
    # Test OneDrive endpoint path
    test_onedrive_endpoint()
    
    print("\n" + "=" * 50)
    print("Test completed!")