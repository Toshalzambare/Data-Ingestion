from celery import Celery
import os
from ingest import ingest_file, ingest_url

celery_app = Celery('tasks', broker='redis://localhost:6379/0', backend='redis://localhost:6379/0')

@celery_app.task(name='ingest_file_task')
def ingest_file_task(file_path: str):
    """Background task for ingesting a physical file."""
    try:
        print(f"Celery worker: Starting file ingestion for {file_path}")
        ingest_file(file_path)
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)
            print(f"Celery worker: Deleted temporary file {file_path}")
    return {"status": "success", "processed_file": file_path}

@celery_app.task(name='ingest_url_task')
def ingest_url_task(url: str):
    """Background task for ingesting a URL."""
    print(f"Celery worker: Starting URL ingestion for {url}")
    ingest_url(url)
    return {"status": "success", "processed_url": url}