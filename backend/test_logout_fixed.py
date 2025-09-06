import requests

# Create a session to maintain cookies
session = requests.Session()

# Test login
print("Testing login...")
response = session.post('http://localhost:8000/auth/login',
                        json={
                            'username_or_email': '69legendt@gmail.com',
                            'password': 'Toshal@321'
                        })
print(f"Login status: {response.status_code}")
print(f"Login cookies: {session.cookies.get_dict()}")

# Test authenticated endpoint /me
print("\nTesting /auth/me endpoint...")
response = session.get('http://localhost:8000/auth/me')
print(f"/auth/me status: {response.status_code}")
if response.status_code == 200:
    print(f"User data: {response.json()}")

# Test logout
print("\nTesting logout...")
response = session.post('http://localhost:8000/auth/logout')
print(f"Logout status: {response.status_code}")
print(f"Logout cookies: {session.cookies.get_dict()}")

# Test authenticated endpoint after logout
print("\nTesting /auth/me endpoint after logout...")
response = session.get('http://localhost:8000/auth/me')
print(f"/auth/me status after logout: {response.status_code}")
if response.status_code == 401:
    print("Success: User is now unauthorized after logout")