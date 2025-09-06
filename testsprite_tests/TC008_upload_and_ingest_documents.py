import requests

BASE_URL = "http://localhost:8000"
USERNAME = "69legendt@gmail.com"
PASSWORD = "Toshal@321"
TIMEOUT = 30


def test_upload_and_ingest_documents():
    login_url = f"{BASE_URL}/auth/login"
    upload_url = f"{BASE_URL}/upload"
    ingest_url = f"{BASE_URL}/ingest_url"
    delete_url = f"{BASE_URL}/delete"

    # 1. Login to get JWT token
    login_payload = {"email": USERNAME, "password": PASSWORD}
    resp_login = requests.post(login_url, json=login_payload, timeout=TIMEOUT)
    assert resp_login.status_code == 200, f"Expected 200 on login, got {resp_login.status_code}"
    login_resp_json = resp_login.json()
    assert 'access_token' in login_resp_json, "Login response missing 'access_token'"
    token = login_resp_json['access_token']
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Test successful document upload
    file_content = b"Hello, this is a test document for upload."
    files = {
        'file': ('test_document.txt', file_content, 'text/plain')
    }
    resp_upload = requests.post(upload_url, headers=headers, files=files, timeout=TIMEOUT)
    assert resp_upload.status_code in (200, 201), f"Expected 200 or 201 on upload, got {resp_upload.status_code}"
    upload_resp_json = resp_upload.json()
    assert 'document_id' in upload_resp_json, "Uploaded response missing 'document_id'"
    document_id = upload_resp_json['document_id']

    try:
        # 3. Test successful ingestion from URL
        valid_doc_url = "https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"
        ingest_payload = {"url": valid_doc_url}
        resp_ingest = requests.post(ingest_url, json=ingest_payload, headers=headers, timeout=TIMEOUT)
        assert resp_ingest.status_code in (200, 202), f"Expected 200 or 202 on ingest_url, got {resp_ingest.status_code}"
        ingest_resp_json = resp_ingest.json()
        assert "ingestion_id" in ingest_resp_json or "status" in ingest_resp_json, "Ingest URL response missing expected keys"

        # 4. Test error handling - upload with no file
        resp_upload_no_file = requests.post(upload_url, headers=headers, files={}, timeout=TIMEOUT)
        assert resp_upload_no_file.status_code >= 400, "Expected error status code on upload without file"

        # 5. Test error handling - ingest with invalid URL format
        invalid_url_payload = {"url": "htp://invalid-url"}
        resp_ingest_invalid_url = requests.post(ingest_url, json=invalid_url_payload, headers=headers, timeout=TIMEOUT)
        assert resp_ingest_invalid_url.status_code >= 400, "Expected error status code on ingest_url with invalid URL"

        # 6. Test error handling - ingest with missing URL field
        resp_ingest_missing_url = requests.post(ingest_url, json={}, headers=headers, timeout=TIMEOUT)
        assert resp_ingest_missing_url.status_code >= 400, "Expected error status code on ingest_url with missing URL field"

    finally:
        # Cleanup: delete the uploaded document if document_id is available
        if 'document_id' in locals():
            delete_payload = {"document_id": document_id}
            try:
                resp_delete = requests.post(delete_url, json=delete_payload, headers=headers, timeout=TIMEOUT)
                # deletion might be async, check for accepted or success
                assert resp_delete.status_code in (200, 202), f"Expected 200 or 202 on delete, got {resp_delete.status_code}"
            except Exception:
                pass


test_upload_and_ingest_documents()
