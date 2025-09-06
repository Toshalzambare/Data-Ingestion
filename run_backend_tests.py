import os
import subprocess
import glob

test_dir = r"C:\Toshal\devlopment\MINE\Temp\Data-Ingestion_updating\testsprite_tests"
test_files = glob.glob(os.path.join(test_dir, "TC*.py"))

total_tests = len(test_files)
passed_tests = 0
failed_tests = 0
failed_test_names = []

print(f"Running {total_tests} backend tests...\n")

for test_file in test_files:
    test_name = os.path.basename(test_file)
    print(f"Running {test_name}...", end=" ")
    
    try:
        result = subprocess.run(
            ["python", test_file],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode == 0:
            print("PASSED")
            passed_tests += 1
        else:
            print("FAILED")
            failed_tests += 1
            failed_test_names.append(test_name)
            if result.stderr:
                print(f"  Error: {result.stderr[:200]}")
    except subprocess.TimeoutExpired:
        print("TIMEOUT")
        failed_tests += 1
        failed_test_names.append(test_name)
    except Exception as e:
        print(f"ERROR: {e}")
        failed_tests += 1
        failed_test_names.append(test_name)

print(f"\n{'='*50}")
print(f"Test Results Summary:")
print(f"Total Tests: {total_tests}")
print(f"Passed: {passed_tests} ({passed_tests/total_tests*100:.1f}%)")
print(f"Failed: {failed_tests} ({failed_tests/total_tests*100:.1f}%)")

if failed_test_names:
    print(f"\nFailed Tests:")
    for name in failed_test_names:
        print(f"  - {name}")
else:
    print("\nAll tests passed!")