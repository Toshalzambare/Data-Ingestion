#!/usr/bin/env python
"""
Run all backend tests and report results
"""

import os
import sys
import subprocess
from pathlib import Path

# Test files to run
TEST_FILES = [
    "TC001_verify_user_registration_with_valid_data.py",
    "TC002_verify_user_login_with_correct_credentials.py",
    "TC003_verify_google_oauth_login_initiation.py",
    "TC004_verify_microsoft_oauth_callback_handling.py",
    "TC005_verify_user_logout_clears_session.py",
    "TC006_verify_password_reset_otp_request.py",
    "TC007_verify_password_reset_with_valid_otp.py",
    "TC008_verify_google_drive_file_listing.py",
    "TC009_verify_manual_google_drive_sync_trigger.py",
    "TC010_verify_google_drive_file_ingestion.py"
]

def run_test(test_file):
    """Run a single test file and return result"""
    test_path = Path(__file__).parent / test_file
    if not test_path.exists():
        return test_file, "SKIP", f"File not found: {test_path}"
    
    try:
        result = subprocess.run(
            [sys.executable, str(test_path)],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode == 0:
            # Check if output contains expected behavior messages
            if "expected behavior" in result.stdout or "test passed" in result.stdout:
                return test_file, "PASS", result.stdout.strip() if result.stdout else "Test passed"
            return test_file, "PASS", "Test completed successfully"
        else:
            error_msg = result.stderr if result.stderr else result.stdout
            return test_file, "FAIL", error_msg
            
    except subprocess.TimeoutExpired:
        return test_file, "TIMEOUT", "Test timed out after 30 seconds"
    except Exception as e:
        return test_file, "ERROR", str(e)

def main():
    print("="*80)
    print("RUNNING BACKEND TEST SUITE")
    print("="*80)
    
    results = []
    passed = 0
    failed = 0
    skipped = 0
    
    for test_file in TEST_FILES:
        print(f"\nRunning {test_file}...")
        test_name, status, message = run_test(test_file)
        results.append((test_name, status, message))
        
        if status == "PASS":
            print(f"  [PASS] Test passed")
            if message and message != "Test completed successfully":
                print(f"    {message}")
            passed += 1
        elif status == "FAIL":
            print(f"  [FAIL] Test failed: {message[:200]}")
            failed += 1
        elif status == "SKIP":
            print(f"  [SKIP] Test skipped: {message}")
            skipped += 1
        else:
            print(f"  [{status}] {message}")
            failed += 1
    
    # Print summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    print(f"Total tests: {len(TEST_FILES)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Skipped: {skipped}")
    print(f"Pass rate: {(passed/len(TEST_FILES)*100):.1f}%")
    
    # Print failed tests details
    if failed > 0:
        print("\n" + "="*80)
        print("FAILED TESTS DETAILS")
        print("="*80)
        for test_name, status, message in results:
            if status in ["FAIL", "ERROR", "TIMEOUT"]:
                print(f"\n{test_name}:")
                print(f"  Status: {status}")
                print(f"  Error: {message[:500]}")
    
    return 0 if failed == 0 else 1

if __name__ == "__main__":
    sys.exit(main())