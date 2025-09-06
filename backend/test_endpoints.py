import requests
import json
import uuid

# Test register endpoint
print("Testing /auth/register endpoint...")
unique_id = uuid.uuid4().hex[:8]
register_data = {
    "email": f"test_{unique_id}@example.com",
    "username": f"testuser_{unique_id}",
    "password": "ValidPass123!",
    "name": "Test User"
}

try:
    response = requests.post('http://localhost:8000/auth/register', json=register_data)
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.text}")
    if response.status_code == 422:
        print("\nValidation Error Details:")
        error_data = response.json()
        if 'detail' in error_data:
            for error in error_data['detail']:
                print(f"  - Field: {error.get('loc', [])[-1] if error.get('loc') else 'unknown'}")
                print(f"    Message: {error.get('msg', 'No message')}")
except Exception as e:
    print(f"Error: {e}")

print("\n" + "="*50 + "\n")

# Test login endpoint
print("Testing /auth/login endpoint...")
login_data = {
    "username_or_email": "69legendt@gmail.com",
    "password": "Toshal@321"
}

try:
    response = requests.post('http://localhost:8000/auth/login', json=login_data)
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.text}")
    if response.status_code == 422:
        print("\nValidation Error Details:")
        error_data = response.json()
        if 'detail' in error_data:
            for error in error_data['detail']:
                print(f"  - Field: {error.get('loc', [])[-1] if error.get('loc') else 'unknown'}")
                print(f"    Message: {error.get('msg', 'No message')}")
except Exception as e:
    print(f"Error: {e}")