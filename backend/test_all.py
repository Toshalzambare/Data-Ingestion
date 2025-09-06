import subprocess
import sys

tests = [
    ("TC001", "Registration", "TC001_verify_user_registration_with_valid_data.py"),
    ("TC002", "Login", "TC002_verify_user_login_with_correct_credentials.py"),
    ("TC003", "Google OAuth", "TC003_verify_google_oauth_login_initiation.py"),
    ("TC004", "Microsoft OAuth", "TC004_verify_microsoft_oauth_callback_handling.py"),
    ("TC005", "Logout", "TC005_verify_user_logout_clears_session.py"),
    ("TC006", "Password Reset OTP", "TC006_verify_password_reset_otp_request.py"),
    ("TC007", "Password Reset", "TC007_verify_password_reset_with_valid_otp.py"),
    ("TC008", "Google Drive Files", "TC008_verify_google_drive_file_listing.py"),
    ("TC009", "Google Drive Sync", "TC009_verify_manual_google_drive_sync_trigger.py"),
    ("TC010", "Google Drive Ingestion", "TC010_verify_google_drive_file_ingestion.py"),
]

passed = 0
failed = 0
results = []

print("=" * 60)
print("BACKEND TEST SUITE EXECUTION")
print("=" * 60)

for test_id, test_name, test_file in tests:
    print(f"\nRunning {test_id}: {test_name}...")
    try:
        result = subprocess.run(
            [sys.executable, f"../testsprite_tests/{test_file}"],
            capture_output=True,
            text=True,
            timeout=30
        )
        if result.returncode == 0:
            print(f"✅ {test_id}: PASSED")
            passed += 1
            results.append((test_id, test_name, "PASSED"))
        else:
            print(f"❌ {test_id}: FAILED")
            print(f"   Error: {result.stderr.split('AssertionError: ')[-1].split('\\n')[0] if 'AssertionError' in result.stderr else 'See details'}")
            failed += 1
            results.append((test_id, test_name, "FAILED"))
    except subprocess.TimeoutExpired:
        print(f"⏱️ {test_id}: TIMEOUT")
        failed += 1
        results.append((test_id, test_name, "TIMEOUT"))
    except Exception as e:
        print(f"⚠️ {test_id}: ERROR - {e}")
        failed += 1
        results.append((test_id, test_name, "ERROR"))

print("\n" + "=" * 60)
print("TEST RESULTS SUMMARY")
print("=" * 60)
print(f"\nTotal Tests: {len(tests)}")
print(f"✅ Passed: {passed}")
print(f"❌ Failed: {failed}")
print(f"Pass Rate: {(passed/len(tests)*100):.1f}%")

print("\n" + "-" * 60)
print("DETAILED RESULTS:")
print("-" * 60)
for test_id, test_name, status in results:
    symbol = "✅" if status == "PASSED" else "❌"
    print(f"{symbol} {test_id}: {test_name} - {status}")