from celery import Celery
import os
from ingest import process_and_store_document

celery_app = Celery('tasks', broker='redis://localhost:6379/0', backend='redis://localhost:6379/0')

@celery_app.task(name='process_file_task')
def process_file_task(temp_file_path: str):
    try:
        print(f"Celery worker: Starting processing for {temp_file_path}")
        process_and_store_document(temp_file_path)
        print(f"Celery worker: Finished processing for {temp_file_path}")
    finally:
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)
            print(f"Celery worker: Deleted temporary file {temp_file_path}")
    return {"status": "success", "processed_file": temp_file_path}