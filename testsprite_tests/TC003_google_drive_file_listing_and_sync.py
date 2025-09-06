import requests

BASE_URL = "http://localhost:8000"
EMAIL = "69legendt@gmail.com"
PASSWORD = "Toshal@321"
TIMEOUT = 30

def get_auth_token():
    login_payload = {"email": EMAIL, "password": PASSWORD}
    headers = {"Accept": "application/json"}
    response = requests.post(f"{BASE_URL}/auth/login", json=login_payload, headers=headers, timeout=TIMEOUT)
    assert response.status_code == 200, f"Login failed with status code {response.status_code}"
    data = response.json()
    assert "access_token" in data, "access_token not present in login response"
    return data["access_token"]

def test_google_drive_file_listing_and_sync():
    token = get_auth_token()
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

    # Step 1: Test GET /drive/files for listing Google Drive files
    try:
        files_response = requests.get(f"{BASE_URL}/drive/files", headers=headers, timeout=TIMEOUT)
        assert files_response.status_code == 200, f"Expected status code 200 but got {files_response.status_code}"
        files_data = files_response.json()
        assert isinstance(files_data, (list, dict)), "Response data should be a list or dict of files"
    except requests.RequestException as e:
        assert False, f"Request to /drive/files failed: {e}"
    except ValueError:
        assert False, "Response from /drive/files is not valid JSON"

    # Step 2: Test POST /drive/trigger-sync to trigger Google Drive sync
    try:
        sync_response = requests.post(f"{BASE_URL}/drive/trigger-sync", headers=headers, timeout=TIMEOUT)
        assert sync_response.status_code in (200, 202), f"Expected status code 200 or 202 but got {sync_response.status_code}"
        sync_data = sync_response.json()
        # We expect some confirmation in response (e.g. message or status)
        assert isinstance(sync_data, dict), "Response data from trigger-sync should be a JSON object"
        assert any(key in sync_data for key in ("message", "status", "result")), "Response JSON should contain message, status or result"
    except requests.RequestException as e:
        assert False, f"Request to /drive/trigger-sync failed: {e}"
    except ValueError:
        assert False, "Response from /drive/trigger-sync is not valid JSON"

    # Additional validation: After triggering sync, list files again should still be accessible
    try:
        files_response_after_sync = requests.get(f"{BASE_URL}/drive/files", headers=headers, timeout=TIMEOUT)
        assert files_response_after_sync.status_code == 200, f"After sync, expected status code 200 but got {files_response_after_sync.status_code}"
        files_data_after_sync = files_response_after_sync.json()
        assert isinstance(files_data_after_sync, (list, dict)), "After sync, response data should be a list or dict of files"
    except requests.RequestException as e:
        assert False, f"Request to /drive/files after sync failed: {e}"
    except ValueError:
        assert False, "Response from /drive/files after sync is not valid JSON"


test_google_drive_file_listing_and_sync()