import requests
from requests.auth import HTTPBasicAuth

BASE_URL = "http://localhost:8000"
AUTH_ENDPOINT = "/auth/forgot-password"
USERNAME = "69legendt@gmail.com"
PASSWORD = "Toshal@321"
TIMEOUT = 30

def test_verify_password_reset_otp_request():
    url = BASE_URL + AUTH_ENDPOINT
    headers = {
        "Content-Type": "application/json"
    }
    payload = {
        "email": USERNAME
    }
    try:
        response = requests.post(
            url,
            json=payload,
            headers=headers,
            auth=HTTPBasicAuth(USERNAME, PASSWORD),
            timeout=TIMEOUT,
        )
    except requests.RequestException as e:
        assert False, f"Request failed: {e}"

    assert response.status_code == 200, f"Expected status code 200, got {response.status_code}"
    response_json = response.json()
    # Assuming the success response contains a message or status field confirming OTP sent
    assert ("message" in response_json or "status" in response_json), "Response missing confirmation field"
    # Optionally check message contents if specified
    if "message" in response_json:
        assert "otp" in response_json["message"].lower() or "sent" in response_json["message"].lower(), \
            f"Unexpected message content: {response_json['message']}"

test_verify_password_reset_otp_request()