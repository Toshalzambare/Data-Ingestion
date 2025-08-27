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
from dotenv import load_dotenv
from models import User, IngestionRule, PendingUpdate


from database import SessionLocal
from models import User,IngestionRule,SyncedFile,PendingUpdate
from security import decrypt_token
from qdrant_client import QdrantClient
from qdrant_client.http import models as rest
from minio import Minio
from langchain.docstore.document import Document
from sqlalchemy.orm import Session
import uuid

load_dotenv()

# --- Client Initializations ---
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
qdrant_client_instance = QdrantClient(url="http://localhost:6333")
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"
sync_redis_client = sync_redis.from_url("redis://localhost:6379", encoding="utf-8", decode_responses=True)


def _is_path_excluded(service, file_item: dict, rules: dict) -> bool:
    """
    Checks if a file should be excluded based on its own attributes or its
    parent folder's path.
    """
    # First, check the file's own name and type
    file_name = file_item.get('name', '').lower()
    file_ext = os.path.splitext(file_name)[1]
    if file_name in rules.get('file_exclude', set()) or file_ext in rules.get('filetype_exclude', set()):
        return True

    # Now, check the folder path ancestry
    all_folders = {}
    page_token = None
    # Fetch all folders in the user's drive once
    while True:
        response = service.files().list(q="mimeType='application/vnd.google-apps.folder' and trashed=false",
                                      spaces='drive',
                                      fields='nextPageToken, files(id, name, parents)',
                                      pageToken=page_token).execute()
        for folder in response.get('files', []):
            all_folders[folder.get('id')] = folder
        page_token = response.get('nextPageToken', None)
        if page_token is None:
            break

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

# --- Progress Publishing Utility ---
def publish_progress(user_email: str, progress: int, message: str, is_done: bool = False,event: str | None = None):
    channel = f"progress:{user_email}"
    data = json.dumps({"progress": progress, "message": message, "is_done": is_done, "event":event })
    sync_redis_client.publish(channel, data)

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

def delete_drive_file_by_id(google_file_id: str, user_email: str):
    publish_progress(user_email, 50, "De-syncing file...")
    # ... (rest of the function is the same) ...
    print(f"--- Deleting file (ID: {google_file_id}) for user {user_email} ---")
    db = SessionLocal()
    try:
        search_filter = rest.Filter(must=[
            rest.FieldCondition(key="metadata.google_file_id", match=rest.MatchValue(value=google_file_id)),
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
        ])
        points, _ = qdrant_client_instance.scroll(collection_name=TEXT_COLLECTION_NAME, scroll_filter=search_filter, limit=1)
        if not points:
             points, _ = qdrant_client_instance.scroll(collection_name=MEDIA_COLLECTION_NAME, scroll_filter=search_filter, limit=1)
        if points:
            file_name = points[0].payload['metadata']['file_name']
            for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
                qdrant_client_instance.delete(collection_name=coll_name, points_selector=rest.FilterSelector(filter=search_filter))
            minio_object_name = f"{user_email}/{file_name}"
            minio_client.remove_object("documents", minio_object_name)
            db.query(SyncedFile).filter(
                SyncedFile.user_email == user_email,
                SyncedFile.file_id == google_file_id
                ).delete(synchronize_session=False)
            db.commit()
            print(f"--- Successfully deleted {file_name} from all systems. ---")
    finally:
        db.close()
    publish_progress(user_email, 100, "De-sync complete.", is_done=True, event="refresh_ui")


def perform_delta_drive_sync(user_email: str):
    publish_progress(user_email, 0, "Checking for updates in Google Drive...", is_done=False)
    creds = _get_credentials_for_user(user_email)
    if not creds: return
    
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user or not user.google_drive_change_token:
            print(f"--- No change token for {user_email}, cannot perform delta sync. ---")
            return

        service = build('drive', 'v3', credentials=creds)
        page_token = user.google_drive_change_token
        
        while page_token is not None:
            response = service.changes().list(
                pageToken=page_token, 
                fields="nextPageToken, newStartPageToken, changes(fileId, removed, file(id, name, mimeType))"
            ).execute()
            
            changes = response.get('changes', [])
            for change in changes:
                file_id = change.get('fileId')
                
                # --- THIS IS THE NEW, CORRECTED LOGIC ---
                if change.get('removed'):
                    change_type = 'deleted'
                    # Look up the deleted file's name in our own database
                    synced_file_entry = db.query(SyncedFile).filter_by(user_email=user_email, file_id=file_id).first()
                    if synced_file_entry:
                        file_name = synced_file_entry.file_name
                    else:
                        # If we don't know about the file, we can't stage a deletion for it.
                        continue
                else:
                    file = change.get('file')
                    if not file or file.get('mimeType') == 'application/vnd.google-apps.folder':
                        continue # Skip folders
                    
                    change_type = 'modified' 
                    file_name = file.get('name')
                # --- END OF NEW LOGIC ---

                exists = db.query(PendingUpdate).filter_by(user_email=user_email, file_id=file_id).first()
                if not exists:
                    new_update = PendingUpdate(
                        user_email=user_email,
                        file_id=file_id,
                        file_name=file_name,
                        change_type=change_type
                    )
                    db.add(new_update)

            db.commit()
            
            if 'newStartPageToken' in response:
                user.google_drive_change_token = response.get('newStartPageToken')
                db.commit()
            page_token = response.get('nextPageToken', None)
            
        print(f"--- Delta check complete for {user_email} ---")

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
    with open(temp_file_path, "wb") as f:
        f.write(fh.getvalue())
    return temp_file_path


def ingest_drive_folder(folder_item, user_email: str):
    """Creates a searchable document for a Google Drive folder."""
    doc = Document(page_content=f"This is a folder named '{folder_item.get('name')}'.")
    # This function needs access to store_text_vectors, so we'll pass it from here.
    # We are not actually storing a file, so some metadata will be placeholder.
    source_url = f"https://www.google.com/drive/folders/{folder_item.get('id')}"
    from ingest import store_text_vectors # Local import to avoid circular dependency
    store_text_vectors([doc], folder_item.get('name'), source_url, None, user_email, folder_item.get('id'))

def perform_initial_drive_sync(user_email: str):
    creds = _get_credentials_for_user(user_email)
    if not creds:
        print(f"Cannot perform initial sync for {user_email}, credentials not found.")
        return
    
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user: return
        user.sync_status = 'syncing'
        db.commit()


        rules = _get_user_rules(user_email, db)
        excluded_folders = rules.get('folder_exclude', set())
        excluded_filetypes = rules.get('filetype_exclude', set())
        excluded_files = rules.get('file_exclude', set())

        service = build('drive', 'v3', credentials=creds)
        publish_progress(user_email, 5, "Fetching file list from Google Drive...")
        
        all_drive_items = []
        page_token = None
        while True:
            results = service.files().list(
                q="trashed=false", pageSize=1000,
                # --- CHANGE: We must fetch the 'parents' field for each file ---
                fields="nextPageToken, files(id, name, mimeType, parents)",
                pageToken=page_token
            ).execute()
            all_drive_items.extend(results.get('files', []))
            page_token = results.get('nextPageToken', None)
            if page_token is None: break

        # --- NEW: Build a map for efficient parent lookups ---
        item_map = {item['id']: item for item in all_drive_items}

        def is_item_excluded(item):
            """Recursively checks if an item or any of its parents are excluded."""
            item_name = item.get('name', '').lower()
            item_ext = os.path.splitext(item_name)[1]

            # Rule 1: Check if the item itself is explicitly excluded
            if item_name in excluded_files or item_ext in excluded_filetypes:
                return True
            
            # Rule 2: Check if the item is a folder that is excluded
            if item_name in excluded_folders:
                return True

            # Rule 3: Recursively check the item's parents
            parent_ids = item.get('parents')
            if parent_ids:
                parent_id = parent_ids[0]
                if parent_id in item_map:
                    # If any parent is excluded, this item is also excluded
                    return is_item_excluded(item_map[parent_id])
            
            return False

        # --- NEW: Filter the list of files based on the exclusion rules ---
        files_to_process = [item for item in all_drive_items if not is_item_excluded(item)]
        
        total_items = len(files_to_process)
        for i, item in enumerate(files_to_process):
            db.refresh(user) # Get the latest status from the DB
            if user.sync_status == 'cancelling':
                print(f"--- Sync cancelled by user {user_email}. Stopping. ---")
                user.sync_status = 'idle' # Reset status
                db.commit()
                publish_progress(user_email, 100, "Sync cancelled.", is_done=True, event="refresh_ui")
                return
            progress_percent = int((i + 1) / total_items * 100) if total_items > 0 else 100
            publish_progress(user_email, progress_percent, f"({i+1}/{total_items}) Syncing: {item['name']}")
            
            if item.get('mimeType') != 'application/vnd.google-apps.folder':
                from celery_worker import ingest_single_drive_file_task 
                ingest_single_drive_file_task.delay(user_email=user_email, google_file_id=item['id'])
        
        # --- (The rest of the function to save the change token is unchanged) ---
        db_user = db.query(User).filter(User.email == user_email).first()
        if db_user:
            start_page_token_response = service.changes().getStartPageToken().execute()
            change_token = start_page_token_response.get('startPageToken')
            db_user.google_drive_change_token = change_token
            db_user.is_initial_sync_complete = True
            db_user.sync_status = 'idle'
            db.commit()
            print(f"--- Initial sync complete for {user_email} ---")
            watch_google_drive(user_email)
            
    except HttpError as error:
        print(f'An error occurred during initial sync for {user_email}: {error}')
    finally:
        db.close()
        
    publish_progress(user_email, 100, "Synchronization complete.", is_done=True, event="refresh_ui")

# ... (the rest of the file: _get_credentials_for_user, list_drive_files, ingest_single_drive_file) ...
# I will also add progress updates to ingest_single_drive_file
# --- REPLACE your 'ingest_single_drive_file' function with this robust, cancellable version ---

def ingest_single_drive_file(user_email: str, google_file_id: str):
    """
    Downloads and ingests a single file from Google Drive, with support for cancellation.
    """
    from ingest import ingest_file
    creds = _get_credentials_for_user(user_email)
    if not creds: return

    db = SessionLocal()
    temp_path = None
    file_name = "Unknown file"
    try:
        # --- Set status to 'syncing' at the start ---
        user = db.query(User).filter(User.email == user_email).first()
        if not user: return
        user.sync_status = 'syncing'
        db.commit()

        service = build('drive', 'v3', credentials=creds)
        file_metadata = service.files().get(fileId=google_file_id, fields='id, name, mimeType').execute()
        file_name = file_metadata.get('name')
        
        publish_progress(user_email, 25, f"Downloading: {file_name}")

        temp_path = download_google_drive_file(service, google_file_id, file_name)

        # --- ADD a final cancellation check before the heavy processing ---
        db.refresh(user)
        if user.sync_status == 'cancelling':
            print(f"--- Sync cancelled by user after download. Cleaning up {file_name}. ---")
            user.sync_status = 'idle'
            db.commit()
            publish_progress(user_email, 100, "Sync cancelled.", is_done=True, event="refresh_ui")
            # The finally block will handle deleting the temp_path
            return

        publish_progress(user_email, 75, f"Processing: {file_name}")
        ingest_file(temp_path, user_email, google_file_id=google_file_id)
        
        # --- Set status back to 'idle' on successful completion ---
        user.sync_status = 'idle'
        db.commit()
        publish_progress(user_email, 100, f"'{file_name}' synced.", is_done=True, event="refresh_ui")

    except HttpError as error:
        print(f'An error occurred during single file ingest for {user_email}: {error}')
        publish_progress(user_email, 100, f"Failed to sync '{file_name}'.", is_done=True, event="refresh_ui")
        # Ensure status is reset on error
        user = db.query(User).filter(User.email == user_email).first()
        if user:
            user.sync_status = 'idle'
            db.commit()
            
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
            print(f"--- Cleaned up temporary file: {os.path.basename(temp_path)} ---")
        db.close()

def _get_credentials_for_user(user_email: str) -> Credentials | None:
    db = SessionLocal()
    try:
        db_user = db.query(User).filter(User.email == user_email).first()
        if not db_user or not db_user.encrypted_refresh_token:
            print(f"--- No refresh token found in DB for user {user_email} ---")
            return None
        refresh_token = decrypt_token(db_user.encrypted_refresh_token)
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
    """
    # Load the public URL from the environment
    public_url = os.getenv("NGROK_URL") + "/google/notifications"
    if not public_url or "YOUR_RANDOM_CHARS" in public_url:
        print("--- WARNING: NGROK_URL not configured in .env, skipping watch setup. ---")
        return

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