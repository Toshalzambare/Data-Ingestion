"""
Celery Worker Configuration

Background task processing for file ingestion, sync operations, and more.
Uses centralized configuration from config.py
"""

from celery import Celery, group, chord
import os
from ingest import ingest_file, ingest_url, ingest_email, publish_progress, bulk_ingest_emails
from google_services import perform_delta_drive_sync, ingest_single_drive_file
from gmail_services import get_all_message_ids, delete_all_emails

from google_services import delete_drive_file_by_id
from models import User, SyncedFile, PendingUpdate
from database import SessionLocal
from googleapiclient.discovery import build
from google_services import _get_credentials_for_user, watch_google_drive
import time
from progress_tracker import progress_tracker

# Import centralized configuration
from config import settings

# Initialize Celery with configuration from settings
celery_app = Celery(
    'tasks',
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend
)

# Celery configuration
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max per task
    worker_prefetch_multiplier=1,  # Prevent worker from grabbing too many tasks
    task_acks_late=True,  # Acknowledge tasks after completion (for reliability)
)



@celery_app.task(name='delete_drive_file_task')
def delete_drive_file_task(user_email: str, file_id: str, start_weight: int, task_weight: int, total_weight: int, task_index: int, total_tasks: int):
    """Background task for deleting a single Google Drive file from all systems."""
    print(f"Celery worker: Starting deletion for file {file_id} by {user_email}")
    # The delete_drive_file_by_id function already sends a final progress message with is_done=True
    delete_drive_file_by_id(file_id, user_email, start_weight, task_weight, total_weight, task_index, total_tasks)
    return {"status": "success", "user": user_email, "deleted_file_id": file_id}


@celery_app.task(name='ingest_file_task')
def ingest_file_task(file_path: str, user_email: str):
    """Background task for ingesting a file for a specific user."""
    try:
        print(f"Celery worker: Starting ingestion for {file_path} by {user_email}")
        ingest_file(file_path, user_email) # Pass user_email
    finally:
        if os.path.exists(file_path) and "temp_files" in file_path:
            try:
                os.remove(file_path)
                print(f"Celery worker: Deleted temporary file {file_path}")
            except PermissionError:
                print(f"Celery worker: Warning - could not delete {file_path}, file may still be in use")
            except Exception as e:
                print(f"Celery worker: Error deleting file: {e}")
            
    return {"status": "success", "processed_file": file_path}

@celery_app.task(name='ingest_url_task')
def ingest_url_task(url: str, user_email: str):
    """Background task for ingesting a URL for a specific user."""
    print(f"Celery worker: Starting URL ingestion for {url} by {user_email}")
    ingest_url(url, user_email) # Pass user_email
    return {"status": "success", "processed_url": url}


@celery_app.task(name='delta_drive_sync_task')
def delta_drive_sync_task(user_email: str):
    """Background task for a delta sync of a user's Google Drive."""
    print(f"Celery worker: Starting delta Drive sync for {user_email}")
    perform_delta_drive_sync(user_email)
    return {"status": "success", "user": user_email}

@celery_app.task(name='delta_onedrive_sync_task')
def delta_onedrive_sync_task(user_id: int):
    """Background task for a delta sync of a user's OneDrive."""
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from onedrive_services import OneDriveService
    from database import SessionLocal
    
    print(f"Celery worker: Starting delta OneDrive sync for user {user_id}")
    db = SessionLocal()
    try:
        OneDriveService.perform_delta_sync(db, user_id)
    finally:
        db.close()
    return {"status": "success", "user_id": user_id}

@celery_app.task(name='ingest_single_onedrive_file_task')
def ingest_single_onedrive_file_task(user_id: int, file_id: str):
    """Background task to ingest a single file from OneDrive."""
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from onedrive_services import OneDriveService
    from database import SessionLocal
    
    print(f"Celery worker: Starting single file ingest for OneDrive file {file_id} by user {user_id}")
    db = SessionLocal()
    try:
        result = OneDriveService.ingest_single_file(db, user_id, file_id)
        return {"status": "success", "user_id": user_id, "file_id": file_id, "result": result}
    except Exception as e:
        print(f"Error ingesting OneDrive file: {str(e)}")
        return {"status": "error", "user_id": user_id, "file_id": file_id, "error": str(e)}
    finally:
        db.close()

@celery_app.task(name='onedrive_sync_selection_task')
def onedrive_sync_selection_task(user_id: int, selected_file_ids: list, selected_file_names: dict):
    """Background task to sync selected OneDrive files."""
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from database import SessionLocal
    from models import User, SyncedFile
    from onedrive_services import OneDriveService
    from google_services import publish_progress
    
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            print(f"User {user_id} not found")
            return
        
        # Reset sync status if it was stuck
        if user.sync_status == 'syncing':
            print(f"Warning: User {user_id} sync status was already 'syncing', resetting...")
        
        user.sync_status = 'syncing'
        db.commit()

        current_synced_files = db.query(SyncedFile).filter(
            SyncedFile.user_email == user.email,
            SyncedFile.source_type == 'onedrive'
        ).all()
        current_synced_ids = {file.file_id for file in current_synced_files}
        new_selection_ids = set(selected_file_ids)
        ids_to_add = list(new_selection_ids - current_synced_ids)
        ids_to_remove = list(current_synced_ids - new_selection_ids)

        if not ids_to_add and not ids_to_remove:
            publish_progress(user.email, 100, "Your OneDrive selection is already up to date.", is_done=True, event="refresh_ui")
            user.sync_status = 'idle'
            db.commit()
            return

        total_tasks = len(ids_to_add) + len(ids_to_remove)
        completed = 0
        
        # Process removals
        from ingest import delete_file_from_all_systems
        
        for file_id in ids_to_remove:
            print(f"Removing OneDrive file {file_id} from sync")
            
            # Get the file name before deleting
            synced_file = db.query(SyncedFile).filter(
                SyncedFile.file_id == file_id,
                SyncedFile.user_email == user.email,
                SyncedFile.source_type == 'onedrive'
            ).first()
            
            if synced_file:
                file_name = synced_file.file_name
                # Delete from all systems (Qdrant, MinIO, and SyncedFile table)
                delete_file_from_all_systems(user.email, file_name, onedrive_file_id=file_id)
                print(f"Deleted OneDrive file {file_name} (ID: {file_id}) from all systems")
            
            completed += 1
            progress = int((completed / total_tasks) * 100)
            publish_progress(user.email, progress, f"Removing files... ({completed}/{total_tasks})")
        
        # Process additions
        for file_id in ids_to_add:
            print(f"Adding OneDrive file {file_id} to sync")
            file_name = selected_file_names.get(file_id, "Unknown")
            
            try:
                # Ingest the file
                result = OneDriveService.ingest_single_file(db, user_id, file_id)
                print(f"Successfully ingested OneDrive file {file_id}")
            except Exception as e:
                print(f"Failed to ingest OneDrive file {file_id}: {str(e)}")
            
            completed += 1
            progress = int((completed / total_tasks) * 100)
            publish_progress(user.email, progress, f"Syncing {file_name}... ({completed}/{total_tasks})")
        
        user.sync_status = 'idle'
        db.commit()
        publish_progress(user.email, 100, "OneDrive sync complete!", is_done=True, event="refresh_ui")
        
    except Exception as e:
        print(f"Error in OneDrive sync selection: {str(e)}")
        if user:
            user.sync_status = 'idle'
            db.commit()
        publish_progress(user.email if user else "", 100, f"Sync failed: {str(e)}", is_done=True)
    finally:
        db.close()

@celery_app.task(name='apply_onedrive_updates_task')
def apply_onedrive_updates_task(user_id: int, update_ids: list):
    """Apply pending OneDrive updates."""
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from database import SessionLocal
    from models import User, PendingUpdate, SyncedFile
    from onedrive_services import OneDriveService
    from google_services import publish_progress
    
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            print(f"User {user_id} not found")
            return
        
        updates = db.query(PendingUpdate).filter(
            PendingUpdate.id.in_(update_ids),
            PendingUpdate.user_email == user.email,
            PendingUpdate.source_type == 'onedrive'
        ).all()
        
        total_updates = len(updates)
        completed = 0
        
        for update in updates:
            try:
                if update.change_type in ['added', 'modified']:
                    # Ingest or re-ingest the file
                    OneDriveService.ingest_single_file(db, user_id, update.file_id)
                elif update.change_type == 'deleted':
                    # Remove the file from our system
                    db.query(SyncedFile).filter(
                        SyncedFile.file_id == update.file_id,
                        SyncedFile.user_email == user.email,
                        SyncedFile.source_type == 'onedrive'
                    ).delete()
                    db.commit()
                
                # Remove the pending update
                db.delete(update)
                db.commit()
                
                completed += 1
                progress = int((completed / total_updates) * 100)
                publish_progress(user.email, progress, f"Applying updates... ({completed}/{total_updates})")
                
            except Exception as e:
                print(f"Failed to apply update {update.id}: {str(e)}")
        
        publish_progress(user.email, 100, "OneDrive updates applied!", is_done=True, event="refresh_ui")
        
    except Exception as e:
        print(f"Error applying OneDrive updates: {str(e)}")
        publish_progress(user.email if user else "", 100, f"Update failed: {str(e)}", is_done=True)
    finally:
        db.close()

@celery_app.task(name='ingest_single_drive_file_task')
def ingest_single_drive_file_task(user_email: str, google_file_id: str, start_weight: int, task_weight: int, total_weight: int, task_index: int, total_tasks: int):
    """Background task to ingest a single file from Google Drive."""
    print(f"Celery worker: Starting single file ingest for file {google_file_id} by {user_email}")
    ingest_single_drive_file(user_email, google_file_id, start_weight, task_weight, total_weight, task_index, total_tasks)
    return {"status": "success", "user": user_email, "file_id": google_file_id}

@celery_app.task(name='ingest_email_task')
def ingest_email_task(user_email: str, message_id: str):
    """Background task for ingesting a single email and its attachments."""
    print(f"Celery worker: Starting email ingestion for message {message_id} by {user_email}")
    ingest_email(user_email, message_id)
    return {"status": "success", "user": user_email, "message_id": message_id}


@celery_app.task(name='bulk_ingest_emails_task')
def bulk_ingest_emails_task(user_email: str, category: str):
    """
    Celery wrapper task for bulk ingesting emails.
    The main logic now lives in the 'ingest' module.
    """
    bulk_ingest_emails(user_email, category)

@celery_app.task(name='bulk_desync_emails_task')
def bulk_desync_emails_task(user_email: str):
    """
    Deletes all synced emails and their attachments for a user.
    """
    publish_progress(user_email, 0, "Starting to de-sync all emails...", is_done=False)
    delete_all_emails(user_email)
    publish_progress(user_email, 100, "All emails have been de-synced.", is_done=True, event="refresh_ui")

# --- CHANGE START ---
# REPLACE the existing 'sync_selection_task' function with this new, weighted version.

@celery_app.task(name='sync_selection_task', bind=True, max_retries=3)
def sync_selection_task(self, user_email: str, selected_file_ids: list, selected_file_names: dict):
    from google_services import _get_credentials_for_user, delete_drive_file_by_id # Local import
    from googleapiclient.discovery import build # Local import
    from ingest import check_for_cancellation, delete_file_from_all_systems

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user:
            print(f"User {user_email} not found")
            return
        
        # Reset sync status if it was stuck
        if user.sync_status == 'syncing':
            print(f"Warning: User {user_email} sync status was already 'syncing', resetting...")
        
        user.sync_status = 'syncing'
        db.commit()

        current_synced_files = db.query(SyncedFile).filter(SyncedFile.user_email == user_email).all()
        current_synced_ids = {file.file_id for file in current_synced_files}
        new_selection_ids = set(selected_file_ids)
        ids_to_add = list(new_selection_ids - current_synced_ids)
        ids_to_remove = list(current_synced_ids - new_selection_ids)

        if not ids_to_add and not ids_to_remove:
            publish_progress(user_email, 100, "Your selection is already up to date.", is_done=True, event="refresh_ui")
            user.sync_status = 'idle'
            db.commit()
            return

        # Define weights for different file categories - text prioritized
        WEIGHTS = { 
            'text': 1,  # Plain text files
            'document': 2,  # Documents (PDF, DOCX)
            'spreadsheet': 3,  # Spreadsheets
            'presentation': 4,  # Presentations
            'image': 8,  # Images
            'audio': 15,  # Audio files
            'video': 20,  # Video files (heaviest)
            'other': 5  # Others
        }
        
        tasks_to_run = []
        creds = _get_credentials_for_user(user_email)
        if not creds: 
            user.sync_status = 'idle'
            db.commit()
            return
        service = build('drive', 'v3', credentials=creds)

        # Get metadata for new files to determine their weight and priority
        for file_id in ids_to_add:
            try:
                meta = service.files().get(fileId=file_id, fields='mimeType,name').execute()
                mime_type = meta.get('mimeType', '').lower()
                file_name = meta.get('name', '').lower()
                
                # Determine weight based on MIME type and extension
                if 'text' in mime_type or file_name.endswith(('.txt', '.md', '.log', '.json', '.xml', '.yml', '.yaml')):
                    weight = WEIGHTS['text']
                elif 'document' in mime_type or 'pdf' in mime_type or file_name.endswith(('.pdf', '.doc', '.docx')):
                    weight = WEIGHTS['document']
                elif 'spreadsheet' in mime_type or file_name.endswith(('.xls', '.xlsx', '.csv')):
                    weight = WEIGHTS['spreadsheet']
                elif 'presentation' in mime_type or file_name.endswith(('.ppt', '.pptx')):
                    weight = WEIGHTS['presentation']
                elif 'video' in mime_type or file_name.endswith(('.mp4', '.avi', '.mov', '.mkv', '.webm')):
                    weight = WEIGHTS['video']
                elif 'audio' in mime_type or file_name.endswith(('.mp3', '.wav', '.ogg', '.m4a')):
                    weight = WEIGHTS['audio']
                elif 'image' in mime_type or file_name.endswith(('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg')):
                    weight = WEIGHTS['image']
                else:
                    weight = WEIGHTS['other']
                    
                tasks_to_run.append({'id': file_id, 'name': meta.get('name', 'Unknown'), 'type': 'ingest', 'weight': weight})
            except Exception as e:
                print(f"Error getting metadata for file {file_id}: {e}")
                tasks_to_run.append({'id': file_id, 'name': 'Unknown', 'type': 'ingest', 'weight': WEIGHTS['other']})

        # Deletions have a small, fixed weight
        for file_id in ids_to_remove:
            file_name = next((f.file_name for f in current_synced_files if f.file_id == file_id), 'Unknown')
            tasks_to_run.append({'id': file_id, 'name': file_name, 'type': 'delete', 'weight': 1})

        # Sort tasks by weight (text files first, videos last)
        tasks_to_run.sort(key=lambda x: x['weight'])
        
        total_weight = sum(task['weight'] for task in tasks_to_run)
        total_tasks = len(tasks_to_run)
        
        # Initialize progress tracking for concurrent execution - this will clear any old progress data
        progress_tracker.init_sync(user_email, total_tasks, total_weight)
        
        # Clear any stale progress messages by publishing a fresh start message
        publish_progress(user_email, 0, "", is_done=False, event="clear_progress")
        
        print(f"Starting sync for user {user_email}: {total_tasks} tasks, total weight: {total_weight}")
        publish_progress(user_email, 0, f"Starting sync for {total_tasks} items (text files prioritized)...", is_done=False)
        
        # With high concurrency, we'll use Celery groups for better parallel execution
        from celery import group, chord
        
        current_weight = 0
        task_signatures = []
        
        for i, task in enumerate(tasks_to_run):
            # Check for cancellation before creating task signatures
            if check_for_cancellation(user_email, db):
                print(f"Cancellation detected during task preparation for {user_email}")
                user.sync_status = 'idle'
                db.commit()
                publish_progress(user_email, 100, "Sync cancelled.", is_done=True, event="refresh_ui")
                return
            
            if task['type'] == 'ingest':
                sig = ingest_single_drive_file_task.si(
                    user_email, task['id'], current_weight, task['weight'], 
                    total_weight, i, total_tasks
                )
                task_signatures.append(sig)
            elif task['type'] == 'delete':
                sig = delete_drive_file_task.si(
                    user_email, task['id'], current_weight, task['weight'], 
                    total_weight, i, total_tasks
                )
                task_signatures.append(sig)
            
            current_weight += task['weight']
        
        # Execute all tasks in parallel using a chord with a completion callback
        if task_signatures:
            print(f"Launching {len(task_signatures)} tasks in parallel for {user_email}")
            
            # Use a chord to run tasks in parallel and call a callback when all are done
            callback = sync_completion_callback.s(user_email=user_email)
            job = chord(task_signatures)(callback)
            
            print(f"Task chord launched for {user_email}")
        else:
            # No tasks to run, mark as complete
            user.sync_status = 'idle'
            db.commit()
            publish_progress(user_email, 100, "No tasks to execute.", is_done=True)
        
    except Exception as e:
        print(f"Error in sync_selection_task: {e}")
        import traceback
        traceback.print_exc()
        user = db.query(User).filter(User.email == user_email).first()
        if user:
            user.sync_status = 'idle'
            db.commit()
        publish_progress(user_email, 100, f"Error during sync: {str(e)}", is_done=True)
    finally:
        # Ensure user status is reset to idle if not already done
        user = db.query(User).filter(User.email == user_email).first()
        if user and user.sync_status == 'syncing':
            user.sync_status = 'idle'
            db.commit()
        db.close()

@celery_app.task(name='sync_completion_callback')
def sync_completion_callback(results, user_email=None):
    """Called when all sync tasks are complete"""
    if not user_email:
        print("Error: user_email not provided to sync_completion_callback")
        return
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if user:
            user.sync_status = 'idle'
            db.commit()
        
        # Mark sync as complete in tracker
        progress_tracker.mark_sync_complete(user_email)
        
        # Send final completion message
        publish_progress(user_email, 100, "All sync tasks completed successfully!", is_done=True, event="refresh_ui")
        print(f"Sync completed for {user_email} - {len(results) if results else 0} tasks processed")
    except Exception as e:
        print(f"Error in sync completion callback: {e}")
        # Ensure user status is reset even on error
        user = db.query(User).filter(User.email == user_email).first()
        if user:
            user.sync_status = 'idle'
            db.commit()
        publish_progress(user_email, 100, "Sync completed with errors.", is_done=True, event="refresh_ui")
    finally:
        db.close()


@celery_app.task(name='apply_updates_task')
def apply_updates_task(user_email: str, update_ids: list):
    """
    Applies a list of approved pending updates.
    """
    db = SessionLocal()
    try:
        updates_to_process = db.query(PendingUpdate).filter(
            PendingUpdate.user_email == user_email,
            PendingUpdate.id.in_(update_ids)
        ).all()

        if not updates_to_process:
            return

        total_tasks = len(updates_to_process)
        publish_progress(user_email, 0, f"Starting to apply {total_tasks} updates...", is_done=False)

        # Calculate total weight based on file types (simplified - all updates have equal weight)
        task_weight = 5  # Default weight for each file
        total_weight = total_tasks * task_weight
        
        # We use enumerate to get the index for each task
        for i, update in enumerate(updates_to_process):
            start_weight = i * task_weight
            
            if update.change_type == 'deleted':
                # Deletion also needs to be a tracked task for the progress bar
                delete_drive_file_task.delay(user_email, update.file_id, start_weight, task_weight, total_weight, i, total_tasks)
            else: # 'added' or 'modified'
                # Pass all required parameters to the ingestion task
                ingest_single_drive_file_task.delay(user_email, update.file_id, start_weight, task_weight, total_weight, i, total_tasks)
            
            # Remove the processed update from the pending list
            db.delete(update)

        db.commit()

    finally:
        db.close()