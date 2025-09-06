import requests
from requests.auth import HTTPBasicAuth

BASE_URL = "http://localhost:8000"
USERNAME = "69legendt@gmail.com"
PASSWORD = "Toshal@321"
TIMEOUT = 30

def test_onedrive_file_listing_and_delta_sync():
    auth = HTTPBasicAuth(USERNAME, PASSWORD)
    headers = {
        "Accept": "application/json"
    }

    # Step 1: Get OneDrive files listing
    try:
        files_response = requests.get(
            f"{BASE_URL}/onedrive/files",
            auth=auth,
            headers=headers,
            timeout=TIMEOUT
        )
        assert files_response.status_code == 200, f"Expected 200 OK from /onedrive/files but got {files_response.status_code}"
        files_json = files_response.json()
        assert isinstance(files_json, dict) or isinstance(files_json, list), "Response /onedrive/files must be a dict or list"
    except Exception as e:
        raise AssertionError(f"Failed to list OneDrive files: {e}")

    # Step 2: Perform delta sync on OneDrive
    try:
        delta_sync_response = requests.post(
            f"{BASE_URL}/onedrive/delta-sync",
            auth=auth,
            headers=headers,
            timeout=TIMEOUT
        )
        assert delta_sync_response.status_code == 200, f"Expected 200 OK from /onedrive/delta-sync but got {delta_sync_response.status_code}"
        delta_sync_json = delta_sync_response.json()
        # Expect delta sync response as dict (may include changes, cursor, etc)
        assert isinstance(delta_sync_json, dict), "Response from /onedrive/delta-sync must be a dict"
        # Optional: check keys presence if known
        expected_keys = {"changes", "cursor"}
        assert expected_keys.intersection(delta_sync_json.keys()), f"Response keys {delta_sync_json.keys()} not contain expected keys like {expected_keys}"
    except Exception as e:
        raise AssertionError(f"Failed to delta sync OneDrive: {e}")

test_onedrive_file_listing_and_delta_sync()