import requests

BASE_URL = "http://localhost:8000"
AUTH_USERNAME = "69legendt@gmail.com"
AUTH_PASSWORD = "Toshal@321"
TIMEOUT = 30

def test_manage_user_profile_and_change_password():
    headers = {"Accept": "application/json"}

    # Step 0: Login to get auth token/cookies
    login_payload = {
        "username_or_email": AUTH_USERNAME,
        "password": AUTH_PASSWORD
    }
    try:
        login_resp = requests.post(
            f"{BASE_URL}/auth/login",
            headers={**headers, "Content-Type": "application/json"},
            json=login_payload,
            timeout=TIMEOUT
        )
        assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
        # Get the authentication cookie or token
        # Assuming JWT token provided in response JSON as 'access_token'
        login_json = login_resp.json()
        assert "access_token" in login_json, "access_token not in login response"
        token = login_json["access_token"]
        auth_headers = {**headers, "Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    except Exception as e:
        assert False, f"Exception on POST /auth/login: {str(e)}"

    # Step 1: GET current user profile
    try:
        get_profile_resp = requests.get(
            f"{BASE_URL}/auth/me", headers=auth_headers, timeout=TIMEOUT
        )
        assert get_profile_resp.status_code == 200, f"GET /auth/me failed: {get_profile_resp.text}"
        profile_data = get_profile_resp.json()
        assert "email" in profile_data and profile_data["email"] == AUTH_USERNAME
    except Exception as e:
        assert False, f"Exception on GET /auth/me: {str(e)}"

    # Step 2: Update user profile via PUT /auth/me
    update_payload = {}
    if "name" in profile_data:
        original_name = profile_data["name"]
        update_payload["name"] = original_name[::-1]  # reverse the current name as new name
    else:
        original_name = None
        update_payload["name"] = "Test User"

    try:
        update_resp = requests.put(
            f"{BASE_URL}/auth/me", 
            headers=auth_headers,
            json=update_payload, 
            timeout=TIMEOUT
        )
        assert update_resp.status_code == 200, f"PUT /auth/me failed: {update_resp.text}"
        updated_profile = update_resp.json()
        assert updated_profile.get("name") == update_payload["name"]
    except Exception as e:
        assert False, f"Exception on PUT /auth/me: {str(e)}"

    # Step 3: Change password with /auth/me/change-password

    # 3.a Test incorrect current password (should fail)
    change_pass_payload_wrong = {
        "current_password": "WrongPassword123!",
        "new_password": "NewPass@1234"
    }
    try:
        resp_wrong = requests.post(
            f"{BASE_URL}/auth/me/change-password",
            headers=auth_headers,
            json=change_pass_payload_wrong,
            timeout=TIMEOUT
        )
        assert resp_wrong.status_code in (400, 401), \
            "Changing password with wrong current password should fail"
    except Exception as e:
        assert False, f"Exception on POST /auth/me/change-password (wrong pw): {str(e)}"

    # 3.b Test new password too weak or invalid format
    change_pass_payload_weak = {
        "current_password": AUTH_PASSWORD,
        "new_password": "123"
    }
    try:
        resp_weak = requests.post(
            f"{BASE_URL}/auth/me/change-password",
            headers=auth_headers,
            json=change_pass_payload_weak,
            timeout=TIMEOUT
        )
        assert resp_weak.status_code == 400, "Weak new password should be rejected"
    except Exception as e:
        assert False, f"Exception on POST /auth/me/change-password (weak pw): {str(e)}"

    # 3.c Test valid password change and revert back to original
    new_password = "NewStrongPass@321"
    try:
        # Change to new password
        resp_change = requests.post(
            f"{BASE_URL}/auth/me/change-password",
            headers=auth_headers,
            json={
                "current_password": AUTH_PASSWORD,
                "new_password": new_password
            },
            timeout=TIMEOUT
        )
        assert resp_change.status_code == 200, f"Password change failed: {resp_change.text}"

        # Now authenticate with new password to verify change
        login_payload_new = {
            "username_or_email": AUTH_USERNAME,
            "password": new_password
        }
        login_new_resp = requests.post(
            f"{BASE_URL}/auth/login",
            headers={**headers, "Content-Type": "application/json"},
            json=login_payload_new,
            timeout=TIMEOUT
        )
        assert login_new_resp.status_code == 200, "Login with new password failed"
        login_new_json = login_new_resp.json()
        assert "access_token" in login_new_json, "access_token not in login response after password change"
        new_token = login_new_json["access_token"]
        auth_headers_new = {**headers, "Authorization": f"Bearer {new_token}", "Content-Type": "application/json"}

        verify_resp = requests.get(
            f"{BASE_URL}/auth/me", headers=auth_headers_new, timeout=TIMEOUT
        )
        assert verify_resp.status_code == 200, "Authentication with new password failed"

    except Exception as e:
        assert False, f"Exception during valid password change: {str(e)}"
    finally:
        # Revert password back to original
        try:
            revert_resp = requests.post(
                f"{BASE_URL}/auth/me/change-password",
                headers=auth_headers_new,
                json={
                    "current_password": new_password,
                    "new_password": AUTH_PASSWORD
                },
                timeout=TIMEOUT
            )
            assert revert_resp.status_code == 200, f"Reverting password failed: {revert_resp.text}"
        except Exception as e:
            print(f"Warning: failed to revert password: {e}")

    # Step 4: Cleanup: revert profile name change (if changed)
    if original_name is not None and profile_data.get("name") != original_name:
        try:
            revert_profile_resp = requests.put(
                f"{BASE_URL}/auth/me",
                headers=auth_headers,
                json={"name": original_name},
                timeout=TIMEOUT
            )
            assert revert_profile_resp.status_code == 200
        except Exception as e:
            print(f"Warning: failed to revert profile name: {e}")

test_manage_user_profile_and_change_password()
