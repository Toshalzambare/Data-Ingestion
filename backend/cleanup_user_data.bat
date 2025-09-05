@echo off
echo ============================================================
echo USER DATA CLEANUP (Keeping Profiles)
echo ============================================================
echo This will DELETE all user data EXCEPT:
echo - User profiles (email, name, password)
echo - Users can still log in after this cleanup
echo.
echo Data to be DELETED:
echo - All chat sessions and messages
echo - All processed files and documents
echo - All MinIO stored files
echo - All Qdrant vectors
echo - All search history
echo ============================================================
echo.
echo Press Ctrl+C to cancel or any key to continue...
pause >nul

cd /d "%~dp0"
python cleanup_scripts.py --mode users

pause