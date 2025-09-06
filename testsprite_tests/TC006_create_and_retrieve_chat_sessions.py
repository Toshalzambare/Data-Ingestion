import requests

BASE_URL = "http://localhost:8000"
TIMEOUT = 30

# Placeholder token for authentication - replace with valid token before running the test
AUTH_TOKEN = "your_valid_token_here"


def test_create_and_retrieve_chat_sessions():
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {AUTH_TOKEN}"
    }

    # Define payload for creating a chat session
    create_payload = {
        "title": "Test Chat Session",
        "description": "This session is created for testing purposes."
    }

    session_id = None
    try:
        # Create a new chat session using POST
        create_resp = requests.post(
            f"{BASE_URL}/api/v2/chat/sessions",
            headers=headers,
            json=create_payload,
            timeout=TIMEOUT
        )
        create_resp.raise_for_status()
        create_data = create_resp.json()
        assert "id" in create_data, "Response JSON missing 'id' field"
        assert create_data.get("title") == create_payload["title"]
        assert create_data.get("description") == create_payload["description"]
        session_id = create_data["id"]

        # Retrieve the created chat session by listing all sessions
        list_resp = requests.get(
            f"{BASE_URL}/api/v2/chat/sessions",
            headers=headers,
            timeout=TIMEOUT
        )
        list_resp.raise_for_status()
        sessions = list_resp.json()
        assert isinstance(sessions, list), "Expected list of chat sessions"
        # Verify the newly created session is in the list with correct data
        session_found = False
        for session in sessions:
            if session.get("id") == session_id:
                session_found = True
                # Check that the retrieved session data matches what was created
                assert session.get("title") == create_payload["title"]
                assert session.get("description") == create_payload["description"]
                break
        assert session_found, f"Created session with id {session_id} not found in list"

        # Retrieve the created chat session individually
        get_resp = requests.get(
            f"{BASE_URL}/api/v2/chat/sessions/{session_id}",
            headers=headers,
            timeout=TIMEOUT
        )
        get_resp.raise_for_status()
        session_data = get_resp.json()
        assert session_data.get("id") == session_id
        assert session_data.get("title") == create_payload["title"]
        assert session_data.get("description") == create_payload["description"]

    except requests.RequestException as e:
        assert False, f"HTTP request failed: {e}"

    finally:
        # Cleanup: delete the created session to keep environment clean
        if session_id is not None:
            try:
                del_resp = requests.delete(
                    f"{BASE_URL}/api/v2/chat/sessions/{session_id}",
                    headers=headers,
                    timeout=TIMEOUT
                )
                # Allow 2xx or 404 if already deleted
                assert del_resp.status_code in (200, 204, 404)
            except requests.RequestException:
                pass


test_create_and_retrieve_chat_sessions()
