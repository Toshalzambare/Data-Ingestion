from celery import Celery
import os
from ingest import ingest_file, ingest_url
from google_services import perform_initial_drive_sync, perform_delta_drive_sync, ingest_single_drive_file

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

@celery_app.task(name='initial_drive_sync_task')
def initial_drive_sync_task(user_email: str):
    """Background task to perform the initial, full sync of a user's Google Drive."""
    print(f"Celery worker: Starting initial Drive sync for {user_email}")
    perform_initial_drive_sync(user_email)
    return {"status": "success", "user": user_email}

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