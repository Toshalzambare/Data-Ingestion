# Restart Celery Worker Instructions

The Gmail authentication has been fixed, but the Celery worker needs to be restarted to load the changes.

## Steps to restart Celery:

1. **Find and stop the current Celery worker process:**
   - Press `Ctrl+C` in the terminal where Celery is running
   - Or if it's running in the background, use Task Manager (Windows) to end the process

2. **Start Celery again:**
   ```bash
   cd backend
   celery -A celery_worker.celery_app worker --loglevel=WARNING --pool=solo
   ```

## What was fixed:

- Gmail services now use Gmail-specific OAuth credentials instead of Google Drive credentials
- This ensures Gmail API calls have the correct scopes (`https://www.googleapis.com/auth/gmail.readonly`)
- The fix is in `gmail_services.py` with a new `_get_gmail_credentials()` function

## Testing:

After restarting Celery, try syncing an email again. It should work without the "insufficient authentication scopes" error.

## Note:

If you're still getting the error after restart, you may need to:
1. Reconnect your Gmail account in the UI (disconnect and connect again)
2. This will ensure the Gmail connector has fresh tokens with correct scopes