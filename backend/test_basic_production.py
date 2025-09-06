#!/usr/bin/env python3
"""
Basic Production Readiness Test Suite
Tests core functionality without Unicode issues
"""

import requests
import time
import json
from datetime import datetime

# Configuration
BASE_URL = "http://localhost:8000"
TEST_USER = {
    "email": "test@example.com",
    "password": "testpass123",
    "username": "testuser"
}

def test_api_health():
    """Test if API is running"""
    try:
        response = requests.get(f"{BASE_URL}/docs", timeout=5)
        return response.status_code == 200
    except:
        return False

def test_authentication():
    """Test authentication flow"""
    results = []
    
    # Register
    try:
        response = requests.post(
            f"{BASE_URL}/auth/register",
            json=TEST_USER
        )
        results.append(("Register", response.status_code in [200, 201, 409]))
    except Exception as e:
        results.append(("Register", False))
    
    # Login
    try:
        response = requests.post(
            f"{BASE_URL}/auth/login",
            json={"username_or_email": TEST_USER["email"], "password": TEST_USER["password"]}
        )
        if response.status_code == 200:
            token = response.json().get("access_token")
            results.append(("Login", bool(token)))
            return results, token
        else:
            results.append(("Login", False))
            return results, None
    except Exception as e:
        results.append(("Login", False))
        return results, None

def test_protected_endpoints(token):
    """Test protected API endpoints"""
    headers = {"Authorization": f"Bearer {token}"}
    results = []
    
    endpoints = [
        ("GET", "/auth/me", "User Profile"),
        ("GET", "/drive/files", "Drive Files"),
        ("GET", "/chats", "Chat Sessions"),
        ("GET", "/auth/connectors/status", "Connector Status")
    ]
    
    for method, endpoint, name in endpoints:
        try:
            if method == "GET":
                response = requests.get(f"{BASE_URL}{endpoint}", headers=headers, timeout=5)
            results.append((name, response.status_code in [200, 201]))
        except:
            results.append((name, False))
    
    return results

def test_database_operations(token):
    """Test database CRUD operations"""
    headers = {"Authorization": f"Bearer {token}"}
    results = []
    
    # Create chat session
    try:
        response = requests.post(
            f"{BASE_URL}/chats",
            headers=headers,
            json={"title": "Test Session", "mode": "chat"}
        )
        if response.status_code == 200:
            session_id = response.json().get("id")
            results.append(("Create Session", True))
            
            # Get session
            response = requests.get(f"{BASE_URL}/chats/{session_id}", headers=headers)
            results.append(("Get Session", response.status_code == 200))
        else:
            results.append(("Create Session", False))
    except:
        results.append(("Create Session", False))
    
    return results

def main():
    print("\n" + "="*60)
    print("BASIC PRODUCTION READINESS TEST")
    print("="*60 + "\n")
    
    # Test API Health
    print("1. API Health Check...")
    if test_api_health():
        print("   [PASS] API is running")
    else:
        print("   [FAIL] API is not accessible")
        return
    
    # Test Authentication
    print("\n2. Authentication Tests...")
    auth_results, token = test_authentication()
    for test_name, passed in auth_results:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"   {status} {test_name}")
    
    if not token:
        print("\n   Cannot continue without authentication")
        return
    
    # Test Protected Endpoints
    print("\n3. Protected Endpoints...")
    endpoint_results = test_protected_endpoints(token)
    for test_name, passed in endpoint_results:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"   {status} {test_name}")
    
    # Test Database Operations
    print("\n4. Database Operations...")
    db_results = test_database_operations(token)
    for test_name, passed in db_results:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"   {status} {test_name}")
    
    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    
    all_results = auth_results + endpoint_results + db_results
    passed = sum(1 for _, p in all_results if p)
    total = len(all_results)
    
    print(f"Passed: {passed}/{total}")
    print(f"Success Rate: {(passed/total)*100:.1f}%")
    
    if passed == total:
        print("\nResult: ALL TESTS PASSED - Application is production ready!")
    else:
        print(f"\nResult: {total - passed} tests failed - Review and fix issues")

if __name__ == "__main__":
    main()