import requests
import uuid

BASE_URL = "http://localhost:8000"
TIMEOUT = 30

def test_verify_user_registration_with_valid_data():
    url = f"{BASE_URL}/auth/register"
    headers = {
        "Content-Type": "application/json"
    }
    unique_id = uuid.uuid4().hex[:8]
    unique_email = f"testuser_{unique_id}@example.com"
    unique_username = f"testuser_{unique_id}"
    payload = {
        "email": unique_email,
        "username": unique_username,
        "password": "ValidPass123!",
        "name": "Test User"
    }

    # Attempt to register a new user without authentication
    response = requests.post(url, json=payload, headers=headers, timeout=TIMEOUT)
    try:
        # Validate response status code for successful registration (commonly 201 Created or 200 OK)
        assert response.status_code in (200, 201), f"Expected status 200 or 201, got {response.status_code}"
        data = response.json()
        # Basic validation that returned data contains expected keys
        # The response should have a user object with email and id
        if "user" in data:
            user_data = data["user"]
            assert "email" in user_data and user_data["email"] == unique_email, "Response missing or incorrect email in user object"
            assert "id" in user_data or "user_id" in user_data, "Response missing user identifier"
        else:
            # At minimum, we should have a message indicating success
            assert "message" in data, "Response missing success indicator"
    finally:
        pass

test_verify_user_registration_with_valid_data()
