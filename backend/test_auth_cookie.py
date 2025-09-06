import requests

# Create a session to maintain cookies
session = requests.Session()

# Login
login_response = session.post(
    "http://localhost:8000/auth/login",
    json={
        "username_or_email": "69legendt@gmail.com",
        "password": "Toshal@321"
    }
)

print(f"Login status: {login_response.status_code}")
print(f"Cookies after login: {session.cookies.get_dict()}")

# Try to access a protected endpoint
me_response = session.get("http://localhost:8000/auth/me")
print(f"\n/auth/me status: {me_response.status_code}")
if me_response.status_code == 200:
    print(f"User data: {me_response.json()}")

# Try to access Google Drive files
drive_response = session.get("http://localhost:8000/drive/files")
print(f"\n/drive/files status: {drive_response.status_code}")
if drive_response.status_code == 200:
    print("Successfully accessed Google Drive files")
elif drive_response.status_code == 403:
    print("User hasn't connected Google Drive (expected)")
else:
    print(f"Error: {drive_response.text[:200]}")