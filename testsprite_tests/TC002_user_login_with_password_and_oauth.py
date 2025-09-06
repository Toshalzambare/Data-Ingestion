import requests
from requests.auth import HTTPBasicAuth

BASE_URL = "http://localhost:8000"
TIMEOUT = 30

def test_user_login_with_password_and_oauth():
    # Credentials for basic auth login
    username = "69legendt@gmail.com"
    password = "Toshal@321"
    login_url = f"{BASE_URL}/auth/login"
    google_login_url = f"{BASE_URL}/auth/google/login"

    # 1. Test successful login with valid password
    try:
        login_payload = {"username_or_email": username, "password": password}
        headers = {"Content-Type": "application/json"}
        resp = requests.post(login_url, json=login_payload, headers=headers, timeout=TIMEOUT)
        assert resp.status_code == 200, f"Expected 200 OK for valid login, got {resp.status_code}"
        resp_json = resp.json()
        # Check for successful login response structure
        assert "message" in resp_json, "Message missing in successful login response"
        assert "user" in resp_json, "User data missing in successful login response"
        assert "email" in resp_json["user"], "Email missing in user data"
        # Note: The actual JWT token is set as an httponly cookie, not returned in the response body
    except requests.exceptions.RequestException as e:
        assert False, f"RequestException during valid login test: {e}"

    # 2. Test login with invalid password
    try:
        invalid_payload = {"username_or_email": username, "password": "wrongpassword"}
        resp_invalid = requests.post(login_url, json=invalid_payload, headers=headers, timeout=TIMEOUT)
        # Expecting 401 Unauthorized or 400 Bad Request for invalid credentials
        assert resp_invalid.status_code in (400, 401), f"Expected 400 or 401 for invalid login, got {resp_invalid.status_code}"
        resp_invalid_json = resp_invalid.json()
        # Assuming error message or code present
        assert "error" in resp_invalid_json or "detail" in resp_invalid_json, "Error message missing in response for invalid login"
    except requests.exceptions.RequestException as e:
        assert False, f"RequestException during invalid login test: {e}"

    # 3. Test Google OAuth login endpoint accessibility (simulate OAuth failure scenario)
    # The /auth/google/login is a GET endpoint usually redirecting to Google OAuth consent screen
    # We verify it responds correctly (e.g., 302 redirect or 200 with proper data)
    try:
        resp_google_oauth = requests.get(google_login_url, timeout=TIMEOUT, allow_redirects=False)
        # The endpoint returns a RedirectResponse, which should be 302 or 307
        # FastAPI defaults to 307 for RedirectResponse
        assert resp_google_oauth.status_code in (302, 307), f"Expected 302 or 307 redirect from Google OAuth login endpoint, got {resp_google_oauth.status_code}"
        # Check that location header exists and points to a Google domain
        location = resp_google_oauth.headers.get("Location", "")
        assert location and "accounts.google.com" in location, f"Redirect location header should point to Google OAuth: {location}"
    except requests.exceptions.RequestException as e:
        assert False, f"RequestException during Google OAuth login endpoint test: {e}"

    # 4. Simulate OAuth failure by calling callback endpoint with invalid parameters
    google_callback_url = f"{BASE_URL}/auth/google/callback"
    try:
        # Call with invalid or missing required OAuth code/state params to simulate failure
        resp_callback = requests.get(google_callback_url, params={"code": "invalid_code", "state": "invalid_state"}, timeout=TIMEOUT, allow_redirects=False)
        # Expect likely a 400 or 401 or redirect back on failure
        assert resp_callback.status_code in (400, 401, 302, 307), f"Expected 400, 401, 302 or 307 for invalid Google OAuth callback, got {resp_callback.status_code}"
        # If JSON response, check error detail, else just proceed.
        if resp_callback.headers.get("Content-Type", "").startswith("application/json"):
            resp_cb_json = resp_callback.json()
            assert "error" in resp_cb_json or "detail" in resp_cb_json, "Error message missing in invalid OAuth callback response"
    except requests.exceptions.RequestException as e:
        assert False, f"RequestException during invalid Google OAuth callback test: {e}"

test_user_login_with_password_and_oauth()
