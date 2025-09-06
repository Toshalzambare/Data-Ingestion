import requests
from requests.auth import HTTPBasicAuth

BASE_URL = "http://localhost:8000"
USERNAME = "69legendt@gmail.com"
PASSWORD = "Toshal@321"
TIMEOUT = 30

def test_verify_user_logout_clears_session():
    session = requests.Session()
    try:
        # Login to get authentication token/session cookie
        login_resp = session.post(
            f"{BASE_URL}/auth/login",
            json={"username_or_email": USERNAME, "password": PASSWORD},
            timeout=TIMEOUT
        )
        assert login_resp.status_code == 200, f"Login failed with status {login_resp.status_code}"
        # Get the access token from the response
        login_data = login_resp.json()
        token = login_data.get("access_token")
        
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        # Logout
        logout_resp = session.post(
            f"{BASE_URL}/auth/logout",
            headers=headers,
            timeout=TIMEOUT
        )
        assert logout_resp.status_code == 200, f"Logout failed with status {logout_resp.status_code}"

        # Verify session data cleared by attempting an authenticated endpoint
        # Use /auth/me without Bearer token to test cookie auth specifically
        auth_test_resp = session.get(
            f"{BASE_URL}/auth/me",
            timeout=TIMEOUT  # Don't send Bearer token to test cookie-based auth
        )
        # Expect unauthorized after logout (cookie should be cleared)
        assert auth_test_resp.status_code == 401, f"Session cookie not cleared after logout, got status {auth_test_resp.status_code}"

    except requests.RequestException as e:
        assert False, f"Request failed: {e}"

test_verify_user_logout_clears_session()