@echo off
echo ============================================================
echo SELECTIVE USER DATA CLEANUP
echo ============================================================
echo This will delete data for a specific user or all users
echo while keeping their profile information intact.
echo ============================================================
echo.

cd /d "%~dp0"

set /p EMAIL="Enter user email (or press Enter to select from list): "

if "%EMAIL%"=="" (
    python cleanup_scripts.py --mode selective
) else (
    python cleanup_scripts.py --mode selective --email %EMAIL%
)

pause