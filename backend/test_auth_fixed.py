import requests
import json

# Create a session to maintain cookies
session = requests.Session()

print("=" * 50)
print("Testing Authentication Fixes")
print("=" * 50)

# Test 1: Login and check token in response
print("\n1. Testing login with token response...")
response = session.post('http://localhost:8000/auth/login',
                        json={
                            'username_or_email': '69legendt@gmail.com',
                            'password': 'Toshal@321'
                        })
print(f"Login status: {response.status_code}")
data = response.json()
print(f"Response has access_token: {'access_token' in data}")
print(f"Response has user data: {'user' in data}")

if 'access_token' in data:
    token = data['access_token']
    print(f"Token received: {token[:20]}...")
    
    # Test 2: Test /auth/me with Bearer token
    print("\n2. Testing /auth/me with Bearer token...")
    headers = {'Authorization': f'Bearer {token}'}
    response = requests.get('http://localhost:8000/auth/me', headers=headers)
    print(f"/auth/me status: {response.status_code}")
    if response.status_code == 200:
        user_data = response.json()
        print(f"User authenticated: {user_data.get('email')}")
    
    # Test 3: Test /auth/me with cookie
    print("\n3. Testing /auth/me with cookie...")
    response = session.get('http://localhost:8000/auth/me')
    print(f"/auth/me status with cookie: {response.status_code}")
    if response.status_code == 200:
        print("Cookie authentication working!")
    
    # Test 4: Test logout
    print("\n4. Testing logout...")
    response = session.post('http://localhost:8000/auth/logout')
    print(f"Logout status: {response.status_code}")
    
    # Test 5: Verify logout worked
    print("\n5. Verifying logout...")
    response = session.get('http://localhost:8000/auth/me')
    print(f"/auth/me after logout (cookie): {response.status_code}")
    
    response = requests.get('http://localhost:8000/auth/me', headers=headers)
    print(f"/auth/me after logout (token still works): {response.status_code}")

print("\n" + "=" * 50)
print("All tests completed!")
print("=" * 50)