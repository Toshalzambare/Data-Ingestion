import requests

def test_verify_google_oauth_login_initiation():
    base_url = "http://localhost:8000"
    endpoint = "/auth/google/login"
    url = base_url + endpoint

    headers = {
        "Accept": "application/json"
    }

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=30,
            allow_redirects=False
        )
    except requests.RequestException as e:
        assert False, f"Request to {url} failed: {e}"

    # Expecting a redirect to Google OAuth URL (FastAPI returns 307 by default for RedirectResponse)
    assert response.status_code in (301, 302, 307), f"Expected redirect status code but got {response.status_code}"

    location = response.headers.get("Location")
    assert location is not None, "Redirect response must include 'Location' header"
    assert "accounts.google.com" in location or "google.com" in location, "Redirect location should point to Google's OAuth endpoint"

test_verify_google_oauth_login_initiation()