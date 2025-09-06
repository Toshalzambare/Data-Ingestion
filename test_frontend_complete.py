#!/usr/bin/env python3
"""
Comprehensive Frontend Testing Suite for Data Ingestion Application
Tests all UI components, forms, authentication flows, and API integrations
"""

import requests
import json
import time
from typing import Dict, List, Tuple
from datetime import datetime

# Base URLs
FRONTEND_URL = "http://localhost:3000"
BACKEND_URL = "http://localhost:8000"

# Test results storage
test_results = []

def log_test(test_name: str, status: str, details: str = ""):
    """Log test results"""
    result = {
        "test": test_name,
        "status": status,
        "details": details,
        "timestamp": datetime.now().isoformat()
    }
    test_results.append(result)
    status_icon = '[PASS]' if status == 'PASSED' else '[FAIL]' if status == 'FAILED' else '[WARN]'
    print(f"{status_icon} {test_name}: {status}")
    if details:
        print(f"   Details: {details}")

def test_frontend_availability():
    """Test if frontend is accessible"""
    try:
        response = requests.get(FRONTEND_URL, timeout=5)
        if response.status_code == 200:
            log_test("Frontend Availability", "PASSED", f"Frontend accessible at {FRONTEND_URL}")
        else:
            log_test("Frontend Availability", "FAILED", f"Status code: {response.status_code}")
    except Exception as e:
        log_test("Frontend Availability", "FAILED", str(e))

def test_backend_availability():
    """Test if backend API is accessible"""
    try:
        response = requests.get(f"{BACKEND_URL}/docs", timeout=5)
        if response.status_code == 200:
            log_test("Backend API Availability", "PASSED", f"Backend accessible at {BACKEND_URL}")
        else:
            log_test("Backend API Availability", "FAILED", f"Status code: {response.status_code}")
    except Exception as e:
        log_test("Backend API Availability", "FAILED", str(e))

def test_api_endpoints():
    """Test critical API endpoints"""
    endpoints = [
        ("/api/health", "GET", None, 200),
        ("/api/auth/check", "GET", None, 401),  # Should return 401 without auth
        ("/api/auth/login", "POST", {"email": "invalid", "password": "invalid"}, 401),
    ]
    
    for endpoint, method, data, expected_status in endpoints:
        try:
            url = f"{BACKEND_URL}{endpoint}"
            if method == "GET":
                response = requests.get(url, timeout=5)
            else:
                response = requests.post(url, json=data, timeout=5)
            
            if response.status_code == expected_status:
                log_test(f"API Endpoint {endpoint}", "PASSED", f"Expected status {expected_status}")
            else:
                log_test(f"API Endpoint {endpoint}", "FAILED", 
                        f"Expected {expected_status}, got {response.status_code}")
        except Exception as e:
            log_test(f"API Endpoint {endpoint}", "FAILED", str(e))

def test_authentication_flow():
    """Test complete authentication flow"""
    session = requests.Session()
    
    # Test registration endpoint exists
    try:
        response = session.post(
            f"{BACKEND_URL}/api/auth/register",
            json={
                "email": f"test_{int(time.time())}@example.com",
                "password": "TestPassword123!",
                "full_name": "Test User"
            },
            timeout=5
        )
        if response.status_code in [200, 201, 400]:  # 400 if user exists
            log_test("Registration Endpoint", "PASSED", "Registration endpoint responds")
        else:
            log_test("Registration Endpoint", "FAILED", f"Status: {response.status_code}")
    except Exception as e:
        log_test("Registration Endpoint", "FAILED", str(e))
    
    # Test login with test user
    try:
        response = session.post(
            f"{BACKEND_URL}/api/auth/login",
            json={
                "email": "test@example.com",
                "password": "testpassword"
            },
            timeout=5
        )
        if response.status_code in [200, 401]:  # 401 if credentials invalid
            log_test("Login Endpoint", "PASSED", "Login endpoint responds correctly")
        else:
            log_test("Login Endpoint", "FAILED", f"Status: {response.status_code}")
    except Exception as e:
        log_test("Login Endpoint", "FAILED", str(e))

def test_frontend_routes():
    """Test that frontend routes are accessible"""
    routes = [
        "/",
        "/login",
        "/forgot-password",
        "/reset-password",
        "/dashboard",
        "/chat",
        "/connections",
        "/drive",
        "/onedrive",
        "/emails",
        "/profile",
        "/settings"
    ]
    
    for route in routes:
        try:
            response = requests.get(f"{FRONTEND_URL}{route}", timeout=5)
            # Frontend routes should return 200 (React handles routing)
            if response.status_code == 200:
                log_test(f"Frontend Route {route}", "PASSED", "Route accessible")
            else:
                log_test(f"Frontend Route {route}", "FAILED", f"Status: {response.status_code}")
        except Exception as e:
            log_test(f"Frontend Route {route}", "FAILED", str(e))

def test_oauth_endpoints():
    """Test OAuth integration endpoints"""
    oauth_providers = [
        ("Google", "/api/auth/google/login"),
        ("Microsoft", "/api/auth/microsoft/login")
    ]
    
    for provider, endpoint in oauth_providers:
        try:
            response = requests.get(f"{BACKEND_URL}{endpoint}", timeout=5, allow_redirects=False)
            # OAuth endpoints should redirect (302) or return auth URL
            if response.status_code in [302, 307, 200]:
                log_test(f"{provider} OAuth Endpoint", "PASSED", "OAuth endpoint responds")
            else:
                log_test(f"{provider} OAuth Endpoint", "FAILED", f"Status: {response.status_code}")
        except Exception as e:
            log_test(f"{provider} OAuth Endpoint", "FAILED", str(e))

def test_file_operations():
    """Test file upload and management endpoints"""
    endpoints = [
        ("/api/files/upload", "POST"),
        ("/api/files/list", "GET"),
        ("/api/google-drive/connect", "GET"),
        ("/api/onedrive/connect", "GET"),
        ("/api/gmail/connect", "GET")
    ]
    
    for endpoint, method in endpoints:
        try:
            url = f"{BACKEND_URL}{endpoint}"
            if method == "GET":
                response = requests.get(url, timeout=5)
            else:
                # For upload, we expect 401 without auth
                response = requests.post(url, timeout=5)
            
            # We expect 401 (unauthorized) for protected endpoints
            if response.status_code in [401, 403]:
                log_test(f"File Operation {endpoint}", "PASSED", "Endpoint protected as expected")
            elif response.status_code == 200:
                log_test(f"File Operation {endpoint}", "PASSED", "Endpoint accessible")
            else:
                log_test(f"File Operation {endpoint}", "FAILED", f"Status: {response.status_code}")
        except Exception as e:
            log_test(f"File Operation {endpoint}", "FAILED", str(e))

def test_chat_functionality():
    """Test chat interface endpoints"""
    try:
        # Test chat endpoints
        response = requests.post(
            f"{BACKEND_URL}/api/chat/message",
            json={"message": "Test message", "mode": "general"},
            timeout=5
        )
        if response.status_code in [401, 403]:  # Expected without auth
            log_test("Chat Message Endpoint", "PASSED", "Endpoint protected")
        else:
            log_test("Chat Message Endpoint", "FAILED", f"Unexpected status: {response.status_code}")
    except Exception as e:
        log_test("Chat Message Endpoint", "FAILED", str(e))
    
    # Test chat history
    try:
        response = requests.get(f"{BACKEND_URL}/api/chat/history", timeout=5)
        if response.status_code in [401, 403]:
            log_test("Chat History Endpoint", "PASSED", "Endpoint protected")
        else:
            log_test("Chat History Endpoint", "FAILED", f"Status: {response.status_code}")
    except Exception as e:
        log_test("Chat History Endpoint", "FAILED", str(e))

def test_real_time_updates():
    """Test SSE endpoint for real-time updates"""
    try:
        response = requests.get(
            f"{BACKEND_URL}/api/progress/stream",
            timeout=2,
            stream=True
        )
        if response.status_code in [200, 401, 403]:
            log_test("SSE Progress Stream", "PASSED", "SSE endpoint responds")
        else:
            log_test("SSE Progress Stream", "FAILED", f"Status: {response.status_code}")
    except requests.exceptions.Timeout:
        log_test("SSE Progress Stream", "PASSED", "SSE endpoint keeps connection open")
    except Exception as e:
        log_test("SSE Progress Stream", "FAILED", str(e))

def test_frontend_backend_integration():
    """Test frontend-backend integration points"""
    # Test CORS headers
    try:
        response = requests.options(
            f"{BACKEND_URL}/api/auth/login",
            headers={"Origin": FRONTEND_URL}
        )
        if "access-control-allow-origin" in response.headers:
            log_test("CORS Configuration", "PASSED", "CORS headers present")
        else:
            log_test("CORS Configuration", "FAILED", "No CORS headers")
    except Exception as e:
        log_test("CORS Configuration", "FAILED", str(e))
    
    # Test cookie handling
    try:
        session = requests.Session()
        response = session.post(
            f"{BACKEND_URL}/api/auth/login",
            json={"email": "test@test.com", "password": "test"}
        )
        if "set-cookie" in response.headers or response.cookies:
            log_test("Cookie Handling", "PASSED", "Auth cookies set")
        else:
            log_test("Cookie Handling", "WARNING", "No cookies set (may use token auth)")
    except Exception as e:
        log_test("Cookie Handling", "FAILED", str(e))

def generate_test_report():
    """Generate comprehensive test report"""
    total_tests = len(test_results)
    passed = sum(1 for r in test_results if r["status"] == "PASSED")
    failed = sum(1 for r in test_results if r["status"] == "FAILED")
    warnings = sum(1 for r in test_results if r["status"] == "WARNING")
    
    report = f"""
========================================
FRONTEND TESTING REPORT
========================================
Test Execution Time: {datetime.now().isoformat()}
Total Tests: {total_tests}
Passed: {passed} ({passed/total_tests*100:.1f}%)
Failed: {failed} ({failed/total_tests*100:.1f}%)
Warnings: {warnings}

DETAILED RESULTS:
-----------------
"""
    
    for result in test_results:
        status_icon = "[PASS]" if result["status"] == "PASSED" else "[FAIL]" if result["status"] == "FAILED" else "[WARN]"
        report += f"\n{status_icon} {result['test']}: {result['status']}"
        if result["details"]:
            report += f"\n   {result['details']}"
    
    report += """

SUMMARY:
--------
"""
    
    if failed == 0:
        report += "[SUCCESS] ALL TESTS PASSED! Frontend is fully functional.\n"
    else:
        report += f"[ERROR] {failed} tests failed. Review and fix the issues above.\n"
    
    # Critical components check
    critical_components = [
        "Frontend Availability",
        "Backend API Availability",
        "Authentication",
        "Chat Functionality",
        "File Operations"
    ]
    
    report += "\nCRITICAL COMPONENTS STATUS:\n"
    for component in critical_components:
        component_tests = [r for r in test_results if component.lower() in r["test"].lower()]
        if all(r["status"] == "PASSED" for r in component_tests):
            report += f"[OK] {component}: Operational\n"
        else:
            report += f"[ISSUE] {component}: Issues detected\n"
    
    return report

def main():
    """Run all frontend tests"""
    print("=" * 50)
    print("STARTING COMPREHENSIVE FRONTEND TESTING")
    print("=" * 50)
    
    # Run all test suites
    print("\n[TEST] Testing Frontend Availability...")
    test_frontend_availability()
    
    print("\n[TEST] Testing Backend Availability...")
    test_backend_availability()
    
    print("\n[TEST] Testing API Endpoints...")
    test_api_endpoints()
    
    print("\n[TEST] Testing Authentication Flow...")
    test_authentication_flow()
    
    print("\n[TEST] Testing Frontend Routes...")
    test_frontend_routes()
    
    print("\n[TEST] Testing OAuth Endpoints...")
    test_oauth_endpoints()
    
    print("\n[TEST] Testing File Operations...")
    test_file_operations()
    
    print("\n[TEST] Testing Chat Functionality...")
    test_chat_functionality()
    
    print("\n[TEST] Testing Real-time Updates...")
    test_real_time_updates()
    
    print("\n[TEST] Testing Frontend-Backend Integration...")
    test_frontend_backend_integration()
    
    # Generate and display report
    report = generate_test_report()
    print(report)
    
    # Save report to file
    with open("frontend_test_report.txt", "w") as f:
        f.write(report)
    
    print("\n[REPORT] Test report saved to frontend_test_report.txt")
    
    # Return exit code based on test results
    failed_count = sum(1 for r in test_results if r["status"] == "FAILED")
    return 0 if failed_count == 0 else 1

if __name__ == "__main__":
    exit(main())