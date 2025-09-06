import requests

# Test Google OAuth endpoint
try:
    response = requests.get('http://localhost:8000/auth/google/login', allow_redirects=False)
    print(f"Status Code: {response.status_code}")
    print(f"Location Header: {response.headers.get('Location', 'Not found')}")
    if response.status_code == 302:
        print("SUCCESS: Endpoint returns 302 redirect as expected")
    else:
        print(f"ISSUE: Endpoint returns {response.status_code} instead of 302")
except Exception as e:
    print(f"Error: {e}")