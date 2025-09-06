import requests

BASE_URL = "http://localhost:8000"
USERNAME = "69legendt@gmail.com"
PASSWORD = "Toshal@321"
TIMEOUT = 30

def test_share_chat_session_and_retrieve_analytics():
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    session_id = None
    share_id = None

    # Step 0: Login to get auth token cookie
    login_resp = requests.post(
        f"{BASE_URL}/auth/login",
        headers=headers,
        json={"username_or_email": USERNAME, "password": PASSWORD},
        timeout=TIMEOUT,
    )
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"

    # Extract session cookie
    cookies = login_resp.cookies

    try:
        # Step 1: Create a new chat session to share
        create_session_resp = requests.post(
            f"{BASE_URL}/api/v2/chat/sessions",
            headers=headers,
            cookies=cookies,
            json={},
            timeout=TIMEOUT,
        )
        assert create_session_resp.status_code == 201, f"Create session failed: {create_session_resp.text}"
        session_data = create_session_resp.json()
        assert "session_id" in session_data, "Response missing session_id"
        session_id = session_data["session_id"]

        # Step 2: Share the created chat session
        share_resp = requests.post(
            f"{BASE_URL}/chats/{session_id}/share",
            headers=headers,
            cookies=cookies,
            json={},
            timeout=TIMEOUT,
        )
        assert share_resp.status_code == 201, f"Share chat session failed: {share_resp.text}"
        share_data = share_resp.json()
        assert "share_id" in share_data, "Response missing share_id"
        share_id = share_data["share_id"]

        # Step 3: Retrieve analytics for the shared chat
        analytics_resp = requests.get(
            f"{BASE_URL}/shares/{share_id}/analytics",
            headers=headers,
            cookies=cookies,
            timeout=TIMEOUT,
        )
        assert analytics_resp.status_code == 200, f"Get analytics failed: {analytics_resp.text}"
        analytics_data = analytics_resp.json()

        # Validate analytics data is a dict and contains expected keys (at least non-empty)
        assert isinstance(analytics_data, dict), "Analytics data is not a dict"
        assert analytics_data, "Analytics data is empty"

    finally:
        # Clean up: delete the shared link if created
        if share_id is not None:
            requests.delete(
                f"{BASE_URL}/shares/{share_id}",
                headers=headers,
                cookies=cookies,
                timeout=TIMEOUT,
            )
        # Clean up: delete the chat session if created
        if session_id is not None:
            requests.delete(
                f"{BASE_URL}/api/v2/chat/sessions/{session_id}",
                headers=headers,
                cookies=cookies,
                timeout=TIMEOUT,
            )

test_share_chat_session_and_retrieve_analytics()
