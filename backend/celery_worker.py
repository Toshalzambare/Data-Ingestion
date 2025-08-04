from celery import Celery
import os
from ingest import ingest_file

celery_app = Celery('tasks', broker='redis://localhost:6379/0', backend='redis://localhost:6379/0')

@celery_app.task(name='ingest_file_task')
def ingest_file_task(file_path: str):
    """Background task for ingesting any physical file."""
    try:
        print(f"Celery worker: Starting ingestion for {file_path}")
        ingest_file(file_path)
    finally:
        # This cleanup is for the initial temp file created by the API server
        if os.path.exists(file_path) and "temp_files" in file_path:
            os.remove(file_path)
            print(f"Celery worker: Deleted temporary file {file_path}")
            
    return {"status": "success", "processed_file": file_path}