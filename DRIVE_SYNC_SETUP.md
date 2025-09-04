# Drive Sync and Update Detection Setup Guide

## Overview
This document explains how to set up and test the drive synchronization and file update detection features for both Google Drive and OneDrive.

## How The System Works

### 1. **Delta Sync Triggers**
The delta sync automatically triggers in these scenarios:

#### **On User Login:**
- **Username/Password Login**: Checks if user has connected Google Drive or OneDrive and triggers respective delta syncs
- **Google OAuth Login**: Triggers Google Drive delta sync if refresh token exists
- **Microsoft OAuth Login**: Triggers OneDrive delta sync after connection
- **App Load/Refresh**: When user refreshes the app or navigates to it, delta sync is triggered via `/auth/me` endpoint
- **Drive Management Page**: When user opens Drive Management, it triggers a sync check

#### **Real-time Updates (Google Drive Only):**
- Webhook notifications trigger immediate delta sync when files change
- Requires NGROK_URL configuration (see below)

### 2. **File Change Detection**
The system detects these types of changes:
- **Added**: New files added to Drive
- **Modified**: Existing files that have been edited
- **Deleted**: Files moved to trash/recycle bin
- **Restored**: Files restored from trash (treated as added)

### 3. **Update Notification Flow**
1. Delta sync detects changes and creates `PendingUpdate` records
2. SSE sends "updates_pending" event to frontend
3. Notification popup appears showing summary of changes
4. User can click to view all updates in the Updates tab
5. User can select which updates to Apply or Ignore

## Setup Instructions

### Prerequisites
1. **Celery Worker Running**:
   ```bash
   cd backend
   celery -A celery_worker worker --loglevel=info --pool=solo
   ```

2. **Redis Running**:
   ```bash
   redis-server
   ```

3. **Database Migrations**:
   ```bash
   cd backend
   alembic upgrade head
   ```

### Google Drive Webhook Setup

#### Option 1: Using Ngrok (Development)
1. Install ngrok: https://ngrok.com/download
2. Start ngrok tunnel:
   ```bash
   ngrok http 8000
   ```
3. Copy the HTTPS URL (e.g., `https://abc123.ngrok.io`)
4. Add to `.env` file:
   ```
   NGROK_URL=https://abc123.ngrok.io
   ```
5. Restart the backend server

#### Option 2: Using a Public URL (Production)
1. Ensure your backend is accessible via HTTPS
2. Add your public URL to `.env`:
   ```
   NGROK_URL=https://your-domain.com
   ```

### OneDrive Setup
OneDrive uses polling-based delta sync, no webhook configuration needed.
Just ensure Microsoft OAuth is properly configured in `.env`:
```
MICROSOFT_CLIENT_ID=your_client_id
MICROSOFT_CLIENT_SECRET=your_secret
MICROSOFT_TENANT_ID=common
```

## Testing the System

### Test 1: Login Delta Sync
1. **Clear any existing session**: Logout or clear cookies
2. **Login** using any method (username/password or Google OAuth)
3. **Check console logs** for:
   ```
   --- Triggering delta sync for user@email.com after login ---
   ```
4. **Wait a few seconds** for the sync to complete
5. **Check for notification**: If there are pending updates, a popup should appear

### Test 2: Manual Sync Check
1. **Open Developer Console** in browser (F12)
2. **Run this command**:
   ```javascript
   fetch('http://localhost:8000/drive/check-updates', { 
     method: 'POST', 
     credentials: 'include' 
   }).then(r => r.json()).then(console.log)
   ```
3. **Expected response**:
   ```json
   {"status": "checking", "message": "Checking for Google Drive updates..."}
   ```

### Test 3: File Change Detection
1. **Make changes in Google Drive**:
   - Add a new file
   - Edit an existing file
   - Delete a file (move to trash)
   
2. **Wait 10-30 seconds** (or trigger manual sync)

3. **Check for notification popup** with summary like:
   ```
   Drive Updates Available
   2 new, 1 modified, 1 deleted
   ```

4. **Click "View All Updates"** to see the Updates tab

5. **In Updates tab**:
   - Select files to process
   - Click "Apply Selected" to sync changes
   - Or click "Ignore Selected" to dismiss

### Test 4: Webhook Testing (Google Drive)
1. **Ensure ngrok is running** and URL is in `.env`
2. **Make a change in Google Drive**
3. **Check backend logs** for:
   ```
   --- Received Google Push Notification ---
   Channel ID: xxx | State: change
   Triggering delta sync for user: email@example.com
   ```
4. **Updates should appear** within seconds

## Troubleshooting

### Updates Not Appearing
1. **Check Celery worker** is running and processing tasks
2. **Check backend logs** for delta sync messages
3. **Verify SSE connection** in browser Network tab (look for `/progress/stream`)
4. **Check database** for PendingUpdate records:
   ```sql
   SELECT * FROM pending_updates WHERE user_email = 'your@email.com';
   ```

### Webhook Not Working
1. **Verify NGROK_URL** is set correctly in `.env`
2. **Check ngrok is running** and accessible
3. **Verify webhook registration** in backend logs:
   ```
   --- Subscribing to Drive notifications. Channel ID: xxx ---
   ```
4. **Check Google Drive API** has push notifications enabled in Google Cloud Console

### OneDrive Not Syncing
1. **Verify Microsoft OAuth** credentials in `.env`
2. **Check connector status**:
   ```javascript
   fetch('http://localhost:8000/auth/connectors/status', { 
     credentials: 'include' 
   }).then(r => r.json()).then(console.log)
   ```
3. **Manually trigger OneDrive sync**:
   ```javascript
   fetch('http://localhost:8000/api/onedrive/delta-sync', { 
     method: 'POST', 
     credentials: 'include' 
   }).then(r => r.json()).then(console.log)
   ```

## Debug Mode
To see detailed sync activity, check these locations:
1. **Backend terminal**: Shows delta sync triggers and webhook notifications
2. **Celery worker terminal**: Shows background task execution
3. **Browser console**: Shows frontend sync checks and SSE events
4. **Browser Network tab**: Monitor SSE stream and API calls

## Common Issues and Solutions

### Issue: "No updates found" even though files changed
**Solution**: The system needs an initial sync point. Make a change AFTER logging in for the first time.

### Issue: Notification doesn't appear
**Solution**: Check if it was previously dismissed. Notifications are suppressed for 5 minutes after dismissal.

### Issue: "Google Drive not connected" error
**Solution**: User needs to connect Google Drive via Profile > Connected Services > Google Drive

### Issue: Updates stuck in "pending"
**Solution**: Ensure Celery worker is running. Check for errors in worker terminal.

## API Endpoints for Testing

- **Check Google Drive Updates**: `POST /drive/check-updates`
- **Check OneDrive Updates**: `POST /api/onedrive/delta-sync`
- **Get Pending Updates Count**: `GET /drive/pending-updates-count`
- **Get All Pending Updates**: `GET /drive/pending-updates`
- **Apply Updates**: `POST /drive/apply-updates`
- **Ignore Updates**: `POST /drive/ignore-updates`

## Success Indicators
✅ Delta sync triggers on every login
✅ Notification popup appears when updates detected
✅ Updates tab shows file changes with correct icons
✅ Apply/Ignore buttons work correctly
✅ Webhook delivers real-time updates (Google Drive)
✅ SSE connection remains stable
✅ No duplicate update entries