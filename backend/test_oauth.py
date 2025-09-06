import requests

# Test Google OAuth login
print("Testing /auth/google/login endpoint...")
try:
    response = requests.get('http://localhost:8000/auth/google/login', allow_redirects=False)
    print(f"Status Code: {response.status_code}")
    print(f"Headers: {dict(response.headers)}")
    if response.status_code in [302, 307]:
        print(f"Redirect Location: {response.headers.get('Location', 'No location header')}")
    else:
        print(f"Response: {response.text}")
except Exception as e:
    print(f"Error: {e}")