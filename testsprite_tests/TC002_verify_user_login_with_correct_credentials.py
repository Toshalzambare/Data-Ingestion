import requests

BASE_URL = "http://localhost:8000"
TIMEOUT = 30

def test_verify_user_login_with_correct_credentials():
    login_url = f"{BASE_URL}/auth/login"
    email = "69legendt@gmail.com"
    password = "Toshal@321"
    headers = {
        "Content-Type": "application/json"
    }
    payload = {
        "username_or_email": email,  # API expects username_or_email field
        "password": password
    }

    try:
        response = requests.post(login_url, json=payload, headers=headers, timeout=TIMEOUT)
    except requests.RequestException as e:
        assert False, f"Request to {login_url} failed with exception: {e}"

    assert response.status_code == 200, f"Expected HTTP 200 OK, got {response.status_code}"
    try:
        data = response.json()
    except ValueError:
        assert False, "Response body is not valid JSON"

    # The API returns user info and sets JWT as httponly cookie, not in response body
    assert "message" in data, "Message field not found in response"
    assert "user" in data, "User data not found in response"
    assert "email" in data["user"], "Email not found in user data"
    assert data["user"]["email"] == email, "Returned email doesn't match login email"


test_verify_user_login_with_correct_credentials()