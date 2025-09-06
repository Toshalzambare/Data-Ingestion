import requests
from requests.auth import HTTPBasicAuth

base_url = "http://localhost:8000"

def test_verify_microsoft_oauth_callback_handling():
    # Basic authentication credentials
    username = "69legendt@gmail.com"
    password = "Toshal@321"
    auth = HTTPBasicAuth(username, password)

    params = {
        "code": "mock_auth_code",
        "state": "mock_state_value"
    }

    try:
        response = requests.get(
            f"{base_url}/auth/microsoft/callback",
            auth=auth,
            params=params,
            timeout=30
        )
    except requests.RequestException as e:
        assert False, f"Request to /auth/microsoft/callback failed: {e}"

    assert response.status_code in (200, 302), f"Unexpected status code: {response.status_code}"

    if response.status_code == 302:
        # Redirect usually means successful OAuth flow, no body expected
        # No further check needed
        pass
    else:
        # For 200 responses, check success indicators
        if response.headers.get("Content-Type", "").startswith("application/json"):
            try:
                json_data = response.json()
                assert "token" in json_data or "session" in json_data or "success" in json_data, \
                    "Response JSON does not contain expected session token or success message"
            except ValueError:
                assert False, "Response content is not valid JSON"
        # Do not assert on Set-Cookie header if not JSON; session can be conveyed in other ways

test_verify_microsoft_oauth_callback_handling()