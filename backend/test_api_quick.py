import requests
import json

# Test registration
print("Testing registration...")
response = requests.post('http://localhost:8000/auth/register', 
                        json={
                            'email': 'testuser999@example.com', 
                            'username': 'testuser999', 
                            'password': 'TestPass123A', 
                            'name': 'Test User'
                        })
print(f"Registration status: {response.status_code}")
print(f"Registration response: {response.text}")

# Test login
print("\nTesting login...")
response = requests.post('http://localhost:8000/auth/login',
                        json={
                            'username_or_email': '69legendt@gmail.com',
                            'password': 'Toshal@321'
                        })
print(f"Login status: {response.status_code}")
print(f"Login response: {response.text}")