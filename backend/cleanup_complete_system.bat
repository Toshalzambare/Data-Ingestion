@echo off
echo ============================================================
echo COMPLETE SYSTEM CLEANUP
echo ============================================================
echo WARNING: This will DELETE ALL DATA including:
echo - All user accounts and profiles
echo - All files from MinIO storage
echo - All vectors from Qdrant
echo - All database records
echo ============================================================
echo.
echo Press Ctrl+C to cancel or any key to continue...
pause >nul

cd /d "%~dp0"
python cleanup_scripts.py --mode complete

pause