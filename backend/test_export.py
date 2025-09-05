#!/usr/bin/env python
"""Test export functionality directly."""

import requests
import json

# Test the export endpoint directly
def test_export():
    # You'll need to get a valid session ID from your database
    session_id = 1  # Replace with actual session ID
    
    # Test markdown export
    response = requests.post(
        f"http://localhost:8000/api/v2/chat/sessions/{session_id}/export",
        json={"format": "markdown"},
        headers={"Content-Type": "application/json"},
        cookies={"session": "your_session_cookie"}  # Replace with actual cookie
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Content-Type: {response.headers.get('content-type')}")
    print(f"Content-Length: {len(response.content)}")
    print(f"First 100 chars: {response.text[:100] if response.text else 'No content'}")
    
    # Save to file to test
    with open("test_export.md", "wb") as f:
        f.write(response.content)
    print("Saved to test_export.md")

if __name__ == "__main__":
    test_export()