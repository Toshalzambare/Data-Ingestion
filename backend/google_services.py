# --- REVISED AND FINALIZED google_services.py ---
import os
import io
import json
import tempfile
import redis as sync_redis
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload
from models import User, IngestionRule, PendingUpdate

from config import settings
from database import SessionLocal
from models import User, IngestionRule, SyncedFile, PendingUpdate
from security import decrypt_token
from qdrant_client import QdrantClient
from qdrant_client.http import models as rest
from minio import Minio
from langchain.docstore.document import Document
from sqlalchemy.orm import Session
import uuid

# --- Client Initializations using centralized config ---
GOOGLE_CLIENT_ID = settings.google_client_id
GOOGLE_CLIENT_SECRET = settings.google_client_secret
minio_client = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_access_key,
    secret_key=settings.minio_secret_key,
    secure=settings.minio_secure
)
qdrant_client_instance = QdrantClient(url=settings.qdrant_url)
TEXT_COLLECTION_NAME = settings.text_collection_name
MEDIA_COLLECTION_NAME = settings.media_collection_name
sync_redis_client = sync_redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)


def _is_path_excluded(all_folders: dict, file_item: dict, rules: dict) -> bool:
    """
    Checks if a file should be excluded based on its own attributes or its
    parent folder's path.
    """
    # First, check the file's own name and type
    file_name = file_item.get('name', '').lower()
    file_ext = os.path.splitext(file_name)[1]
    if file_name in rules.get('file_exclude', set()) or file_ext in rules.get('filetype_exclude', set()):
        return True

    # Recursively check parents
    parent_ids = file_item.get('parents')
    if not parent_ids:
        return False # No parents, so it can't be in an excluded folder

    current_parent_id = parent_ids[0]
    while current_parent_id in all_folders:
        parent_folder = all_folders[current_parent_id]
        if parent_folder.get('name', '').lower() in rules.get('folder_exclude', set()):
            return True # Found an excluded folder in the path
        
        # Move up to the next parent
        parent_ids = parent_folder.get('parents')
        if not parent_ids:
            break
        current_parent_id = parent_ids[0]
        
    return False


def _get_user_rules(user_email: str, db: Session):
    """Fetches and organizes a user's ingestion rules from the database."""
    rules = db.query(IngestionRule).filter(IngestionRule.user_email == user_email).all()
    organized_rules = {
        'folder_exclude': set(),
        'filetype_exclude': set(),
        'file_exclude': set()
    }
    for rule in rules:
        if rule.rule_type in organized_rules:
            # Add the folder name or file extension (e.g., '.zip')
            organized_rules[rule.rule_type].add(rule.value.lower())
    return organized_rules

def _calculate_weighted_progress(local_progress, start_weight, task_weight, total_weight):
     if total_weight == 0: return 100
     # How much progress this task contributes to the total
     progress_contribution = (local_progress / 100) * task_weight
     # The final percentage is the sum of previous tasks' weights plus this task's contribution
     overall_percentage = ((start_weight + progress_contribution) / total_weight) * 100
     return int(overall_percentage)


# --- Progress Publishing Utility ---
def publish_progress(user_email: str, progress: int, message: str, is_done: bool = False, event: str | None = None, task_index: int = None, total_tasks: int = None):
    channel = f"progress:{user_email}"
    
    if task_index is not None and total_tasks is not None and total_tasks > 1:
        message = f"[{task_index + 1}/{total_tasks}] {message}"
    
    # Ensure event is set to 'progress' if not specified
    if event is None:
        event = "progress"
    
    # Ensure progress is always a valid number between 0 and 100
    progress = max(0, min(100, int(progress or 0)))
    
    # Ensure message is always a string
    message = str(message) if message is not None else ""
    
    # Create complete progress data with all required fields
    data = {
        "progress": progress, 
        "message": message, 
        "is_done": bool(is_done), 
        "event": event,
        "task_id": f"{user_email}_{event}_{progress}"  # Add consistent task_id
    }
    
    # Add optional fields if provided
    if task_index is not None:
        data["task_index"] = int(task_index)
    if total_tasks is not None:
        data["total_tasks"] = int(total_tasks)
    
    json_data = json.dumps(data)
    
    try:
        result = sync_redis_client.publish(channel, json_data)
        print(f"Progress published to {channel}: {message} (listeners: {result})")
    except Exception as e:
        print(f"Error publishing progress: {e}")

# --- (Parser functions _parse_google_form, _parse_google_app_script are unchanged) ---
def _parse_google_form(service, file_id, file_name):
    form = service.forms().get(formId=file_id).execute()
    content = f"Form Title: {form['info']['title']}\n\n"
    if form['info'].get('description'):
        content += f"Description: {form['info']['description']}\n\n"
    for item in form.get('items', []):
        title = item.get('title', 'No Title')
        question_item = item.get('questionItem')
        if question_item:
            question_type = list(question_item['question']['choiceQuestion']['type'].lower()) if question_item['question'].get('choiceQuestion') else 'TEXT'
            content += f"- Question: '{title}' (Type: {question_type})\n"
    temp_dir = "temp_files"
    temp_file_path = os.path.join(temp_dir, f"{file_name}.txt")
    with open(temp_file_path, "w", encoding="utf-8") as f:
        f.write(content)
    return temp_file_path

def _parse_google_app_script(service, file_id, file_name):
    content = service.projects().getContent(scriptId=file_id).execute()
    full_script_content = f"App Script Project: {file_name}\n\n"
    for file in content.get('files', []):
        full_script_content += f"--- File: {file['name']}.{file['type'].lower()} ---\n"
        full_script_content += file.get('source', '')
        full_script_content += "\n\n"
    temp_dir = "temp_files"
    temp_file_path = os.path.join(temp_dir, f"{file_name}.txt")
    with open(temp_file_path, "w", encoding="utf-8") as f:
        f.write(full_script_content)
    return temp_file_path
# --- (End of unchanged parser functions) ---

# In backend/google_services.py

def delete_drive_file_by_id(google_file_id: str, user_email: str, start_weight: int, task_weight: int, total_weight: int, task_index: int, total_tasks: int, is_cancellation: bool = False):
    """
    Deletes a file from Qdrant, MinIO, and the synced_files table.
    This version robustly fetches the filename from Qdrant.
    """
    print(f"--- Deleting file (ID: {google_file_id}) for user {user_email} ---")
    db = SessionLocal()
    try:
        # Step 1: Find the file in Qdrant to get its metadata (like file_name)
        search_filter = rest.Filter(must=[
            rest.FieldCondition(key="metadata.google_file_id", match=rest.MatchValue(value=google_file_id)),
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
        ])
        
        # We need to find the point to get the filename for MinIO deletion
        points, _ = qdrant_client_instance.scroll(collection_name=TEXT_COLLECTION_NAME, scroll_filter=search_filter, limit=1)
        if not points:
             points, _ = qdrant_client_instance.scroll(collection_name=MEDIA_COLLECTION_NAME, scroll_filter=search_filter, limit=1)

        if points:
            file_name = points[0].payload['metadata']['file_name']
            
            # Step 2: Delete from Qdrant (all vectors for this file_id)
            for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
                qdrant_client_instance.delete(collection_name=coll_name, points_selector=rest.FilterSelector(filter=search_filter))

            # Step 3: Delete from MinIO - try both new and legacy paths
            possible_paths = [
                f"{user_email}/google_drive/{file_name}",  # New structure
                f"{user_email}/{file_name}"  # Legacy path
            ]
            for minio_path in possible_paths:
                try:
                    minio_client.remove_object("documents", minio_path)
                except:
                    pass  # Continue trying other paths

            # Step 4: Delete from the synced_files table in PostgreSQL
            db.query(SyncedFile).filter(
                SyncedFile.user_email == user_email,
                SyncedFile.file_id == google_file_id
            ).delete(synchronize_session=False)
            db.commit()

            print(f"--- Successfully deleted {file_name} from all systems. ---")
        else:
            print(f"--- File {google_file_id} not found in Qdrant for user {user_email}. Cleaning up DB just in case. ---")
            db.query(SyncedFile).filter(
                SyncedFile.user_email == user_email,
                SyncedFile.file_id == google_file_id
            ).delete(synchronize_session=False)
            db.commit()

    finally:
        db.close()
    
    # Update progress tracker for concurrent execution
    from progress_tracker import progress_tracker
    result = progress_tracker.update_task_progress(user_email, task_weight, is_complete=True)
    
    if result:
        final_message = "Sync cancelled." if is_cancellation else f"[{result['completed_tasks']}/{result['total_tasks']}] File removed."
        publish_progress(
            user_email, 
            result['progress'], 
            final_message,
            is_done=result['is_complete'],
            event="refresh_ui" if result['is_complete'] else None
        )
    else:
        # Fallback to old method
        final_progress = _calculate_weighted_progress(100, start_weight, task_weight, total_weight)
        final_message = "Sync cancelled." if is_cancellation else "De-sync complete."
        publish_progress(user_email, final_progress, final_message, is_done=False, task_index=task_index, total_tasks=total_tasks)


def perform_delta_drive_sync(user_email: str):
    publish_progress(user_email, 0, "Checking for updates in Google Drive...", is_done=False)
    creds = _get_credentials_for_user(user_email)
    if not creds: return
    
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user: return

        service = build('drive', 'v3', credentials=creds)

        if not user.google_drive_change_token:
            print(f"--- No change token for {user_email}. Fetching initial start token. ---")
            response = service.changes().getStartPageToken().execute()
            start_token = response.get('startPageToken')
            user.google_drive_change_token = start_token
            db.commit()
            print(f"--- Initial token saved for {user_email}. Next sync will detect changes. ---")
            publish_progress(user_email, 100, "Initial sync point established.", is_done=True)
            return

        page_token = user.google_drive_change_token
        
        while page_token is not None:
            # Request the 'trashed' field to correctly detect deletions
            response = service.changes().list(
                pageToken=page_token, 
                fields="nextPageToken, newStartPageToken, changes(fileId, removed, file(id, name, mimeType, trashed))"
            ).execute()
            print(f"--- GOOGLE API RESPONSE (Move to Bin Test): {response} ---")
            changes = response.get('changes', [])
            for change in changes:
                file_id = change.get('fileId')
                
                # If a change for this file is already pending, skip it.
                if db.query(PendingUpdate).filter_by(user_email=user_email, file_id=file_id).first():
                    continue

                is_removed_forever = change.get('removed')
                file_metadata = change.get('file')
                is_trashed = file_metadata.get('trashed') if file_metadata else False

                # Determine if the file is considered 'deleted' in our system
                if is_removed_forever or is_trashed:
                    # File was moved to bin or deleted forever.
                    # Only stage this if we were tracking the file.
                    synced_file_entry = db.query(SyncedFile).filter_by(user_email=user_email, file_id=file_id).first()
                    if synced_file_entry:
                        new_update = PendingUpdate(
                            user_email=user_email, file_id=file_id,
                            file_name=synced_file_entry.file_name, change_type='deleted'
                        )
                        db.add(new_update)
                elif file_metadata:
                    # File was added, modified, or restored.
                    if 'folder' in file_metadata.get('mimeType', ''):
                        continue # Ignore folders

                    is_currently_synced = db.query(SyncedFile).filter_by(user_email=user_email, file_id=file_id).first()
                    
                    # If a file is not trashed and not in our sync list, it's 'added'.
                    # This correctly handles both brand new files and files restored from the bin.
                    change_type = 'modified' if is_currently_synced else 'added'
                    
                    new_update = PendingUpdate(
                        user_email=user_email, file_id=file_id,
                        file_name=file_metadata.get('name'), change_type=change_type
                    )
                    db.add(new_update)

            db.commit()
            
            if 'newStartPageToken' in response:
                user.google_drive_change_token = response.get('newStartPageToken')
                db.commit()
            page_token = response.get('nextPageToken', None)
            
        print(f"--- Delta check complete for {user_email} ---")
        if any(db.new):
           publish_progress(user_email, 0, "", is_done=False, event="updates_pending")

    except HttpError as error:
        print(f'An error occurred during delta sync for {user_email}: {error}')
    finally:
        db.close()
    
    publish_progress(user_email, 100, "Update check complete.", is_done=True)


def download_google_drive_file(service, file_id, file_name):
    # ... (this function is unchanged) ...
    export_mimetypes = {
        'application/vnd.google-apps.document': {'mimeType': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'extension': '.docx'},
        'application/vnd.google-apps.spreadsheet': {'mimeType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'extension': '.xlsx'},
        'application/vnd.google-apps.presentation': {'mimeType': 'application/vnd.openxmlformats-officedocument.presentationml.presentation', 'extension': '.pptx'},
        'application/vnd.google-apps.drawing': {'mimeType': 'image/svg+xml', 'extension': '.svg'}
    }
    file_metadata = service.files().get(fileId=file_id, fields='mimeType, name').execute()
    mime_type = file_metadata.get('mimeType')
    if mime_type == 'application/vnd.google-apps.form':
        return _parse_google_form(service, file_id, file_name)
    if mime_type == 'application/vnd.google-apps.script':
        return _parse_google_app_script(service, file_id, file_name)
    base_name, _ = os.path.splitext(file_name)
    if mime_type in export_mimetypes:
        temp_filename = base_name + export_mimetypes[mime_type]['extension']
        request = service.files().export_media(fileId=file_id, mimeType=export_mimetypes[mime_type]['mimeType'])
    else:
        if mime_type == 'application/vnd.google-apps.colab':
            temp_filename = base_name + '.ipynb'
        else:
            temp_filename = file_name
        request = service.files().get_media(fileId=file_id)
    temp_dir = "temp_files"
    os.makedirs(temp_dir, exist_ok=True)
    temp_file_path = os.path.join(temp_dir, temp_filename)
    fh = io.BytesIO()
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while not done:
        status, done = downloader.next_chunk()
        print(f"Download {temp_filename}: {int(status.progress() * 100)}%.")
    
    # Write file and ensure it's properly closed
    with open(temp_file_path, "wb") as f:
        f.write(fh.getvalue())
    
    # Close the BytesIO buffer to free memory
    fh.close()
    
    return temp_file_path


def ingest_drive_folder(folder_item, user_email: str):
    """Creates a searchable document for a Google Drive folder."""
    doc = Document(page_content=f"This is a folder named '{folder_item.get('name')}'.")
    # This function needs access to store_text_vectors, so we'll pass it from here.
    # We are not actually storing a file, so some metadata will be placeholder.
    source_url = f"https://www.google.com/drive/folders/{folder_item.get('id')}"
    from ingest import store_text_vectors # Local import to avoid circular dependency
    store_text_vectors([doc], folder_item.get('name'), source_url, None, user_email, folder_item.get('id'))


def ingest_single_drive_file(user_email: str, google_file_id: str, start_weight: int, task_weight: int, total_weight: int, task_index: int, total_tasks: int):
    """
    Downloads, ingests a single file from Drive, and updates the synced_files table.
    """
    print(f"Starting ingest_single_drive_file for {google_file_id} by {user_email}")
    from ingest import ingest_file
    from progress_tracker import progress_tracker
    
    creds = _get_credentials_for_user(user_email)
    if not creds:
        print(f"No credentials found for {user_email}")
        # Mark task as complete even if failed
        progress_tracker.update_task_progress(user_email, task_weight, is_complete=True)
        return

    db = SessionLocal()
    temp_path = None
    file_name = "Unknown file"
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user: return
        user.sync_status = 'syncing'
        db.commit()

        service = build('drive', 'v3', credentials=creds)
        file_metadata = service.files().get(fileId=google_file_id, fields='id, name, mimeType').execute()
        file_name = file_metadata.get('name')
        
        # Report file download starting (25% of this file's progress)
        result = progress_tracker.update_task_progress(
            user_email, task_weight, file_name, is_complete=False, progress_percent=25
        )
        if result:
            msg = f"Downloading: {file_name}"
            if result['in_progress_files']:
                msg += f" (Processing: {', '.join(result['in_progress_files'][:2])}...)"
            publish_progress(user_email, result['progress'], msg, is_done=False)
        
        temp_path = download_google_drive_file(service, google_file_id, file_name)

        db.refresh(user)
        if user.sync_status == 'cancelling':
            print(f"--- Sync cancelled by user. Deleting all data for {file_name}. ---")
            
            # Clean up the downloaded file and any partial data
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except:
                    pass
            
            # Delete from all systems with cancellation flag
            delete_drive_file_by_id(google_file_id, user_email, start_weight, task_weight, total_weight, task_index, total_tasks, is_cancellation=True)
            return
        
        # Use the actual downloaded file name which has the correct extension
        actual_file_name = os.path.basename(temp_path)
        
        # Pass file name for progress tracking
        ingest_file(temp_path, user_email, google_file_id=google_file_id, 
                   file_name=actual_file_name, task_weight=task_weight)
        
    
        exists = db.query(SyncedFile).filter_by(user_email=user_email, file_id=google_file_id).first()
        if not exists:
            new_synced_file = SyncedFile(
                user_email=user_email,
                file_id=google_file_id,
                file_name=file_name
            )
            db.add(new_synced_file)

        # Don't set sync_status to idle here - let the completion callback handle it
        db.commit()
        
        # Mark this file as complete (100% of this file's progress)
        result = progress_tracker.update_task_progress(
            user_email, task_weight, file_name, is_complete=True, progress_percent=100
        )
        if result:
            msg = f"[{result['completed_tasks']}/{result['total_tasks']}] '{file_name}' completed"
            if result['in_progress_files']:
                msg += f" (Still processing: {', '.join(result['in_progress_files'])})"
            publish_progress(
                user_email, 
                result['progress'], 
                msg,
                is_done=result['is_complete'],
                event="refresh_ui" if result['is_complete'] else None
            )
    
    except HttpError as error:
        print(f'An error occurred during single file ingest for {user_email}: {error}')
        final_progress = _calculate_weighted_progress(100, start_weight, task_weight, total_weight)
        publish_progress(user_email, final_progress, f"Failed to sync '{file_name}'.", is_done=True, event="refresh_ui")
        user = db.query(User).filter(User.email == user_email).first()
        if user:
            user.sync_status = 'idle'
            db.commit()
            
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
                print(f"--- Cleaned up temporary file: {os.path.basename(temp_path)} ---")
            except PermissionError as e:
                print(f"--- Warning: Could not delete temp file {os.path.basename(temp_path)}: {e} ---")
                # Try again after a short delay
                import time
                time.sleep(0.5)
                try:
                    os.remove(temp_path)
                    print(f"--- Successfully deleted on retry: {os.path.basename(temp_path)} ---")
                except:
                    print(f"--- File will be cleaned up later: {os.path.basename(temp_path)} ---")
            except Exception as e:
                print(f"--- Error deleting temp file: {e} ---")
        db.close()

def _get_credentials_for_user(user_email: str) -> Credentials | None:
    db = SessionLocal()
    try:
        # First get the user
        db_user = db.query(User).filter(User.email == user_email).first()
        if not db_user:
            print(f"--- User not found: {user_email} ---")
            return None
        
        # Then get the Google Drive connector for this user
        from models import Connector
        connector = db.query(Connector).filter(
            Connector.user_id == db_user.id,
            Connector.service_name == 'google_drive',
            Connector.is_active == True
        ).first()
        
        if not connector or not connector.encrypted_refresh_token:
            print(f"--- No Google Drive connector found for user {user_email} ---")
            return None
            
        refresh_token = decrypt_token(connector.encrypted_refresh_token)
        creds = Credentials.from_authorized_user_info(
            info={
                "refresh_token": refresh_token,
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        )
        return creds
    finally:
        db.close()

def list_drive_files(user_email: str):
    creds = _get_credentials_for_user(user_email)
    if not creds:
        return {"error": "User credentials not found or are invalid. Please try signing in again."}
    try:
        service = build('drive', 'v3', credentials=creds)
        results = service.files().list(
            pageSize=20, 
            fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
            orderBy="modifiedTime desc"
        ).execute()
        items = results.get('files', [])
        print(f"--- Successfully fetched {len(items)} files from Google Drive for {user_email} ---")
        return {"files": items}
    except HttpError as error:
        print(f'An error occurred while calling Drive API: {error}')
        return {"error": str(error)}
    
def watch_google_drive(user_email: str):
    """
    Tells Google to send notifications for Drive changes to our public webhook.
    Requires BACKEND_URL to be publicly accessible (production with proper domain).
    """
    if not settings.backend_url or "localhost" in settings.backend_url:
        print("--- INFO: Skipping Google Drive watch - BACKEND_URL is not publicly accessible. ---")
        print("--- Real-time sync requires a public domain. Manual sync still works. ---")
        return

    public_url = f"{settings.backend_url}/google/notifications"

    creds = _get_credentials_for_user(user_email)
    if not creds: return

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user or not user.google_drive_change_token:
            print(f"--- Cannot create watch channel for {user_email}, user/token not ready. ---")
            return

        service = build('drive', 'v3', credentials=creds)
        
        channel_id = str(uuid.uuid4())
        
        body = { 'id': channel_id, 'type': 'web_hook', 'address': public_url }
        
        print(f"--- Subscribing to Drive notifications. Channel ID: {channel_id} ---")
        
        user.google_channel_id = channel_id
        db.commit()
        
        service.changes().watch(pageToken=user.google_drive_change_token, body=body).execute()

    except HttpError as error:
        print(f"An error occurred subscribing to notifications: {error}")
    finally:
        db.close()

def get_all_drive_files(user_email: str, page_token: str = None):
    """
    Fetches a paginated list of all files (non-folders) from a user's Google Drive.
    """
    creds = _get_credentials_for_user(user_email)
    if not creds:
        return {"error": "User credentials not found."}
    
    try:
        service = build('drive', 'v3', credentials=creds)
        
        results = service.files().list(
            q="mimeType != 'application/vnd.google-apps.folder' and trashed=false",
            pageSize=100, # A larger page size for this view
            fields="nextPageToken, files(id, name)",
            pageToken=page_token
        ).execute()
        
        return results

    except HttpError as error:
        print(f'An error occurred while calling Drive API: {error}')
        return {"error": str(error)}
    

def get_full_drive_tree(user_email: str):
     """
     Fetches all files and folders from a user's Drive and builds a
     hierarchical tree structure.
     """
     creds = _get_credentials_for_user(user_email)
     if not creds: return {"error": "User credentials not found."}
     
     try:
         service = build('drive', 'v3', credentials=creds)
         all_drive_items = []
         page_token = None
         
         while True:
             response = service.files().list(
                 q="trashed=false",
                 pageSize=1000,
                 fields="nextPageToken, files(id, name, mimeType, parents)",
                 pageToken=page_token
             ).execute()
             all_drive_items.extend(response.get('files', []))
             page_token = response.get('nextPageToken', None)
             if not page_token: break
         
         item_map = {item['id']: item for item in all_drive_items}
         for item in item_map.values():
             item['children'] = []

         root_items = []
         for item in item_map.values():
             if item.get('parents'):
                 parent_id = item['parents'][0]
                 if parent_id in item_map:
                     item_map[parent_id]['children'].append(item)
                 else:
                     root_items.append(item)
             else:
                root_items.append(item)
         
         return {"tree": root_items}

     except HttpError as error:
         print(f'An error occurred while building Drive tree: {error}')
         return {"error": str(error)}