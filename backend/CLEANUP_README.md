# Data Cleanup Scripts

## Overview
These scripts provide different levels of data cleanup for the Data Ingestion System. Use them carefully as they permanently delete data.

## Available Scripts

### 1. Complete System Cleanup
**Files:** `cleanup_complete_system.bat` (Windows) / `cleanup_complete_system.sh` (Linux/Mac)

**What it does:**
- Deletes ALL data from the system
- Removes all user accounts and profiles
- Clears all files from MinIO storage
- Deletes all vectors from Qdrant
- Truncates all database tables

**Use case:** Complete system reset, development environment cleanup

**WARNING:** This is irreversible and will require users to re-register!

### 2. User Data Cleanup (Keep Profiles)
**Files:** `cleanup_user_data.bat` (Windows) / `cleanup_user_data.sh` (Linux/Mac)

**What it does:**
- Keeps user profiles (email, password, name)
- Deletes all user-generated content:
  - Chat sessions and messages
  - Processed files and documents
  - Search history
  - Focus sessions
  - Citations
- Clears MinIO storage
- Clears Qdrant vectors

**Use case:** Reset user data while maintaining user accounts

**Result:** Users can still log in but will see empty workspace

### 3. Selective User Cleanup
**Files:** `cleanup_selective_user.bat` (Windows)

**What it does:**
- Allows cleaning data for specific user(s)
- Interactive selection from user list
- Option to clean all users or specific user
- Preserves user profiles

**Use case:** Remove data for specific users who request deletion

## Usage

### Windows
Simply double-click the `.bat` file for the cleanup level you need:
- `cleanup_complete_system.bat` - Complete system wipe
- `cleanup_user_data.bat` - Keep profiles, delete data
- `cleanup_selective_user.bat` - Select specific users

### Linux/Mac
First, make the scripts executable:
```bash
chmod +x cleanup_*.sh
```

Then run:
```bash
./cleanup_complete_system.sh  # Complete system wipe
./cleanup_user_data.sh        # Keep profiles, delete data
```

### Python Direct Usage
You can also run the Python script directly:

```bash
# Complete system cleanup
python cleanup_scripts.py --mode complete

# User data cleanup (keep profiles)
python cleanup_scripts.py --mode users

# Selective user cleanup (interactive)
python cleanup_scripts.py --mode selective

# Selective user cleanup (specific email)
python cleanup_scripts.py --mode selective --email user@example.com
```

## Safety Features

1. **Confirmation Required:** All scripts require explicit confirmation
   - Complete cleanup: Type "DELETE ALL"
   - User cleanup: Type "YES"
   - Selective: Type "YES"

2. **Transaction Safety:** Database operations use transactions
3. **Detailed Logging:** All operations are logged with timestamps
4. **Graceful Error Handling:** Continues even if some operations fail

## What Gets Deleted

### Database Tables (in order):
1. `chat_citations` - Citation references in messages
2. `chat_messages` - All chat messages
3. `focus_sessions` - Research focus sessions
4. `chat_sessions` - Chat conversation sessions
5. `search_history` - User search queries
6. `processed_files` - File processing records
7. `gmail_attachments` - Email attachments
8. `emails` - Synced emails
9. `synced_drive_files` - Google Drive files
10. `onedrive_files` - OneDrive files
11. `file_processing_tasks` - Background tasks
12. `processing_rules` - User-defined rules
13. `users` - User accounts (only in complete cleanup)

### External Storage:
- **MinIO:** All objects in the knowledge-base bucket
- **Qdrant:** All vectors in the knowledge_base collection

## Recovery

**There is NO recovery after running these scripts!**

Before running:
1. Consider backing up your database
2. Export important data using the application's export features
3. Ensure you have copies of important files

## Development Use

For development environments, you can modify the scripts to:
- Skip confirmation prompts (add `--force` flag)
- Target specific environments (modify `.env` file path)
- Add test data after cleanup

## Troubleshooting

### Script won't run
- Ensure Python is installed and in PATH
- Check that all dependencies are installed: `pip install -r requirements.txt`
- Verify database connection settings in `.env`

### MinIO connection fails
- Check MinIO is running: `http://localhost:9000`
- Verify credentials in `.env`

### Qdrant connection fails
- Check Qdrant is running: `http://localhost:6333`
- Verify port settings in `.env`

### Database errors
- Check PostgreSQL is running
- Verify database exists and user has permissions
- Check `DATABASE_URL` in `.env`

## Important Notes

1. **Production Warning:** Never run complete cleanup on production without backup
2. **User Communication:** Inform users before running cleanup
3. **Timing:** Run during maintenance windows
4. **Logs:** Check logs in console output for any errors
5. **Partial Cleanup:** If script fails midway, manually check what was deleted

## Support

For issues or questions about these cleanup scripts, please refer to the main application documentation or contact the system administrator.