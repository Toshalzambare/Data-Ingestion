from celery import Celery
import os
from ingest import ingest_file, ingest_url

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