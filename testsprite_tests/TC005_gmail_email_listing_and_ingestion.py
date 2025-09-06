import requests

BASE_URL = "http://localhost:8000"
TOKEN = "your_valid_jwt_token_here"  # Replace with actual JWT token
TIMEOUT = 30

def test_gmail_email_listing_and_ingestion():
    category = "inbox"  # Common category for testing email listing

    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {TOKEN}"
    }

    # Step 1: List emails by category
    list_emails_url = f"{BASE_URL}/emails/list/{category}"
    try:
        list_response = requests.get(list_emails_url, headers=headers, timeout=TIMEOUT)
    except requests.RequestException as e:
        assert False, f"Exception during listing emails: {e}"

    assert list_response.status_code == 200, f"Expected 200 on email listing, got {list_response.status_code}"
    emails_list = list_response.json()
    assert isinstance(emails_list, list), "Emails list response is not a list"

    if emails_list:
        # Pick a message_id from listed emails
        message_id = None
        # Try to find a message_id key or string in list items
        for item in emails_list:
            if isinstance(item, dict) and "message_id" in item and isinstance(item["message_id"], str):
                message_id = item["message_id"]
                break
            elif isinstance(item, str):
                message_id = item
                break
        if not message_id:
            # If no proper message_id found, try first item as string id
            first = emails_list[0]
            message_id = first if isinstance(first, str) else None

        assert message_id, "No valid message_id found from email list to test ingestion"

        # Step 2: Ingest specific email by message_id
        ingest_email_url = f"{BASE_URL}/emails/{message_id}/ingest"
        try:
            ingest_response = requests.post(ingest_email_url, headers=headers, timeout=TIMEOUT)
        except requests.RequestException as e:
            assert False, f"Exception during ingesting email: {e}"

        # Ingestion can either return success or failure if already ingested or invalid message_id
        assert ingest_response.status_code in (200, 202, 204), (
            f"Expected success status on ingesting email, got {ingest_response.status_code}"
        )
    else:
        # No emails present - this is a valid scenario but ingestion test can't proceed
        # Just assert the emails list is empty correctly
        assert emails_list == [], "Emails list empty but response json is not an empty list"

test_gmail_email_listing_and_ingestion()