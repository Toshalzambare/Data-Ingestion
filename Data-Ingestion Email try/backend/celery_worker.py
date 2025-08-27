from celery import Celery
import os
from ingest import ingest_file, ingest_url, ingest_email, publish_progress, bulk_ingest_emails
from google_services import perform_delta_drive_sync, ingest_single_drive_file
from gmail_services import get_all_message_ids, delete_all_emails

from google_services import delete_drive_file_by_id
from models import User, SyncedFile, PendingUpdate
from database import SessionLocal
from googleapiclient.discovery import build
from google_services import _get_credentials_for_user, watch_google_drive

celery_app = Celery('tasks', broker='redis://localhost:6379/0', backend='redis://localhost:6379/0')

@celery_app.task(name='ingest_file_task')
def ingest_file_task(file_path: str, user_email: str):
    """Background task for ingesting a file for a specific user."""
    try:
        print(f"Celery worker: Starting ingestion for {file_path} by {user_email}")
        ingest_file(file_path, user_email) # Pass user_email
    finally:
        if os.path.exists(file_path) and "temp_files" in file_path:
            os.remove(file_path)
            print(f"Celery worker: Deleted temporary file {file_path}")
            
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

@celery_app.task(name='ingest_single_drive_file_task')
def ingest_single_drive_file_task(user_email: str, google_file_id: str):
    """Background task to ingest a single file from Google Drive."""
    print(f"Celery worker: Starting single file ingest for file {google_file_id} by {user_email}")
    ingest_single_drive_file(user_email, google_file_id)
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

@celery_app.task(name='sync_selection_task')
def sync_selection_task(user_email: str, selected_file_ids: list, selected_file_names: dict):
    """
    Compares the new user selection with the old, and dispatches ingest/delete tasks.
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user or user.sync_status == 'syncing':
             print(f"--- Sync already in progress for {user_email}. Aborting new selection sync. ---")
             return
        user.sync_status = 'syncing'
        db.commit()
        publish_progress(user_email, 0, "Processing your new file selection...", is_done=False)

        # Get the current state from the database
        current_synced_files = db.query(SyncedFile).filter(SyncedFile.user_email == user_email).all()
        current_synced_ids = {file.file_id for file in current_synced_files}
        
        new_selection_ids = set(selected_file_ids)

        # Calculate what needs to be added and what needs to be removed
        ids_to_add = new_selection_ids - current_synced_ids
        ids_to_remove = current_synced_ids - new_selection_ids

        # Process removals
        if ids_to_remove:
            publish_progress(user_email, 25, f"De-syncing {len(ids_to_remove)} files...", is_done=False)
            for file_id in ids_to_remove:
                delete_drive_file_by_id(file_id, user_email)

        # Process additions
        if ids_to_add:
            publish_progress(user_email, 50, f"Syncing {len(ids_to_add)} new files...", is_done=False)
            for file_id in ids_to_add:
                # We need to re-import the task here for Celery to avoid circular dependencie
                ingest_single_drive_file_task.delay(user_email, file_id)
        
        # Update the database to reflect the new state
        publish_progress(user_email, 90, "Finalizing selection...", is_done=False)
        db.query(SyncedFile).filter(SyncedFile.user_email == user_email).delete()
        
        new_synced_entries = []
        for file_id in new_selection_ids:
            new_synced_entries.append(
                SyncedFile(user_email=user_email, file_id=file_id, file_name=selected_file_names.get(file_id, "Unknown Name"))
            )
        
        db.bulk_save_objects(new_synced_entries)
        db.commit()

        publish_progress(user_email, 100, "Your file selection has been updated.", is_done=True, event="refresh_ui")

    finally:
        user = db.query(User).filter(User.email == user_email).first()
        if user:
            user.sync_status = 'idle'
            db.commit()
        db.close()

@celery_app.task(name='apply_updates_task')
def apply_updates_task(user_email: str, update_ids: list):
    """
    Applies a list of approved pending updates.
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user or user.sync_status == 'syncing':
             print(f"--- Sync already in progress for {user_email}. Aborting new selection sync. ---")
             return
        user.sync_status = 'syncing'
        db.commit()
        updates_to_process = db.query(PendingUpdate).filter(
            PendingUpdate.user_email == user_email,
            PendingUpdate.id.in_(update_ids)
        ).all()

        if not updates_to_process:
            return

        total = len(updates_to_process)
        publish_progress(user_email, 0, f"Starting to apply {total} updates...", is_done=False)

        for i, update in enumerate(updates_to_process):
            progress = int((i + 1) / total * 100)
            publish_progress(user_email, progress, f"Applying update for: {update.file_name}", is_done=False)

            if update.change_type == 'deleted':
                # This function already handles deletion from Qdrant, MinIO, and our synced_files table.
                delete_drive_file_by_id(update.file_id, user_email)
            else: # 'added' or 'modified'
                # Ingest the file
                ingest_single_drive_file_task.delay(user_email, update.file_id)
            # Remove the processed update from the pending list
            db.delete(update)

        db.commit()
        publish_progress(user_email, 100, "All approved updates have been applied.", is_done=True, event="refresh_ui")

    finally:
        user = db.query(User).filter(User.email == user_email).first()
        if user:
            user.sync_status = 'idle'
            db.commit()
        db.close()