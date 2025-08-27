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



@celery_app.task(name='delete_drive_file_task')
def delete_drive_file_task(user_email: str, file_id: str, task_index: int, total_tasks: int):
    """Background task for deleting a single Google Drive file from all systems."""
    print(f"Celery worker: Starting deletion for file {file_id} by {user_email}")
    # The delete_drive_file_by_id function already sends a final progress message with is_done=True
    delete_drive_file_by_id(file_id, user_email, task_index, total_tasks)
    return {"status": "success", "user": user_email, "deleted_file_id": file_id}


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
def ingest_single_drive_file_task(user_email: str, google_file_id: str, task_index: int, total_tasks: int):
    """Background task to ingest a single file from Google Drive."""
    print(f"Celery worker: Starting single file ingest for file {google_file_id} by {user_email}")
    ingest_single_drive_file(user_email, google_file_id, task_index, total_tasks)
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
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user or user.sync_status == 'syncing':
            return
        user.sync_status = 'syncing'
        db.commit()

        current_synced_files = db.query(SyncedFile).filter(SyncedFile.user_email == user_email).all()
        current_synced_ids = {file.file_id for file in current_synced_files}
        new_selection_ids = set(selected_file_ids)
        ids_to_add = list(new_selection_ids - current_synced_ids)
        ids_to_remove = list(current_synced_ids - new_selection_ids)

        all_tasks_to_run = ids_to_add + ids_to_remove
        total_tasks = len(all_tasks_to_run)

        if total_tasks == 0:
            publish_progress(user_email, 100, "Your selection is already up to date.", is_done=True, event="refresh_ui")
            return

        publish_progress(user_email, 0, f"Starting sync for {total_tasks} items...")

        task_index = 0
        for file_id in ids_to_remove:
            delete_drive_file_task.delay(user_email, file_id, task_index, total_tasks)
            task_index += 1

        for file_id in ids_to_add:
            ingest_single_drive_file_task.delay(user_email, file_id, task_index, total_tasks)
            task_index += 1
        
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