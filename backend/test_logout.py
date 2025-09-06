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

# Test authenticated endpoint
print("\nTesting authenticated endpoint...")
response = session.get('http://localhost:8000/auth/connectors')
print(f"Connectors status: {response.status_code}")

# Test logout
print("\nTesting logout...")
response = session.post('http://localhost:8000/auth/logout')
print(f"Logout status: {response.status_code}")
print(f"Logout cookies: {session.cookies.get_dict()}")

# Test authenticated endpoint after logout
print("\nTesting authenticated endpoint after logout...")
response = session.get('http://localhost:8000/auth/connectors')
print(f"Connectors status after logout: {response.status_code}")