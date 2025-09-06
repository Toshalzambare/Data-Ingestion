import requests
import json

BASE_URL = "http://localhost:8000"

def test_verified_login():
    """Test login with verified test user"""
    # Use the verified test user credentials
    login_data = {
        "username_or_email": "testuser",  # or "test@example.com"
        "password": "TestPassword123!"
    }
    
    response = requests.post(
        f"{BASE_URL}/auth/login",
        json=login_data
    )
    
    print(f"Login Status: {response.status_code}")
    
    if response.status_code == 200:
        print("[SUCCESS] Login successful with verified user!")
        print(f"Response: {response.text[:200]}...")
        
        # Check for session cookie
        if 'session_token' in response.cookies:
            print(f"Session Token received: {response.cookies['session_token'][:50]}...")
            return response.cookies['session_token']
    else:
        print(f"[FAILED] Login failed: {response.text}")
    
    return None

def test_authenticated_endpoint(token):
    """Test an authenticated endpoint"""
    headers = {}
    cookies = {}
    
    if token:
        cookies['session_token'] = token
    
    # Test accessing a protected endpoint
    response = requests.get(
        f"{BASE_URL}/auth/me",
        cookies=cookies
    )
    
    print(f"\n/auth/me Status: {response.status_code}")
    
    if response.status_code == 200:
        print("[SUCCESS] Authenticated endpoint accessible!")
        user_data = response.json()
        print(f"User Data: {json.dumps(user_data, indent=2)}")
    else:
        print(f"[FAILED] Cannot access protected endpoint: {response.text}")

if __name__ == "__main__":
    print("Testing with Verified User...")
    print("=" * 50)
    
    token = test_verified_login()
    
    if token:
        test_authenticated_endpoint(token)
    
    print("\n" + "=" * 50)
    print("Test completed!")