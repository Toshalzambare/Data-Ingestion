import requests
import time

BASE_URL = "http://localhost:8000"
TIMEOUT = 30

def test_user_registration_with_valid_and_invalid_data():
    headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }
    
    # Generate a unique email and username to avoid duplicate user errors
    unique_id = int(time.time() * 1000)
    unique_email = f"testuser_valid_{unique_id}@example.com"
    unique_username = f"testuser_{unique_id}"

    valid_user = {
        "email": unique_email,
        "username": unique_username,
        "password": "StrongP@ssw0rd1",
        "name": "Test User"
    }
    
    # Invalid registration data examples
    invalid_users = [
        {},  # Empty payload
        {"email": "invalid-email", "username": "test", "password": "pwd"},  # Invalid email and weak password
        {"email": "testuser1@example.com", "username": "test1"},  # Missing password
        {"username": "test2", "password": "StrongP@ssw0rd1"},  # Missing email
        {"email": "", "username": "", "password": ""},  # Empty fields
        {"email": "testuser2@example.com", "username": "test3", "password": "short"},  # Password too short
        {"email": "testuser3@example.com", "username": "test4", "password": "NoNumbersOrSpecials"},  # Password weak
        {"email": "testuser4@example.com", "password": "StrongP@ssw0rd1"},  # Missing username
        {"email": "testuser5@example.com", "username": "ab", "password": "StrongP@ssw0rd1"},  # Username too short
    ]
    
    # Test successful registration with valid data
    try:
        response = requests.post(
            f"{BASE_URL}/auth/register",
            json=valid_user,
            headers=headers,
            timeout=TIMEOUT
        )
        assert response.status_code == 201 or response.status_code == 200, f"Expected 201/200 but got {response.status_code}"
        response_json = response.json()
        # Check for either the user object in response or check if there's a message field
        if "user" in response_json:
            user_data = response_json["user"]
            assert "email" in user_data, "Response missing email in user object"
            assert user_data.get("email") == valid_user["email"], "Registered email does not match"
        elif "email" in response_json:
            assert response_json.get("email") == valid_user["email"], "Registered email does not match"
        else:
            # At minimum, we should have a success message
            assert "message" in response_json, "Response missing success indicator"
    except Exception as e:
        raise AssertionError(f"Valid registration failed: {e}")
    
    # Test registration with invalid data - expect 400 or other client error codes
    for invalid_data in invalid_users:
        try:
            response = requests.post(
                f"{BASE_URL}/auth/register",
                json=invalid_data,
                headers=headers,
                timeout=TIMEOUT
            )
            # Expect failure status codes
            assert response.status_code >= 400 and response.status_code < 500, (
                f"Expected client error status for invalid data, got {response.status_code} for data: {invalid_data}"
            )
            resp_json = {}
            try:
                resp_json = response.json()
            except Exception:
                pass
            # Basic check for error message presence
            assert (
                "error" in resp_json or "detail" in resp_json or response.text
            ), "Expected error message in response for invalid data"
        except Exception as e:
            raise AssertionError(f"Invalid registration data test failed for {invalid_data}: {e}")

test_user_registration_with_valid_and_invalid_data()
