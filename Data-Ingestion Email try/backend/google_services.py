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
from sqlalchemy.orm import Session

load_dotenv()

# --- Client Initializations ---
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
qdrant_client_instance = QdrantClient(url="http://localhost:6333")
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"
sync_redis_client = sync_redis.from_url("redis://localhost:6379", encoding="utf-8", decode_responses=True)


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

# In backend/google_services.py

def delete_drive_file_by_id(google_file_id: str, user_email: str):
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

            # Step 3: Delete from MinIO
            minio_object_name = f"{user_email}/{file_name}"
            minio_client.remove_object("documents", minio_object_name)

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


def ingest_single_drive_file(user_email: str, google_file_id: str):
    """
    Downloads, ingests a single file from Drive, and updates the synced_files table.
    """
    from ingest import ingest_file
    creds = _get_credentials_for_user(user_email)
    if not creds: return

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
        
        publish_progress(user_email, 25, f"Downloading: {file_name}")
        temp_path = download_google_drive_file(service, google_file_id, file_name)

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
        
    
        exists = db.query(SyncedFile).filter_by(user_email=user_email, file_id=google_file_id).first()
        if not exists:
            new_synced_file = SyncedFile(
                user_email=user_email,
                file_id=google_file_id,
                file_name=file_name
            )
            db.add(new_synced_file)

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
        
        # Fetch all items (files and folders)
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
        
        # Build a map for easy lookup and initialize children list
        item_map = {item['id']: item for item in all_drive_items}
        for item in item_map.values():
            item['children'] = []

        # Assemble the tree structure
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


def _get_drive_map_from_cache_or_api(user_email: str, service):
    """
    Retrieves the user's full Drive file map from Redis cache.
    If not cached, it fetches from the Google Drive API and caches it for 10 minutes.
    """
    cache_key = f"drive_map:{user_email}"
    try:
        cached_map = sync_redis_client.get(cache_key)
        if cached_map:
            print(f"--- Found Drive map in cache for user {user_email} ---")
            return json.loads(cached_map)
    except Exception as e:
        print(f"--- Redis cache read error: {e}. Fetching from API. ---")

    print(f"--- No cache found for {user_email}. Fetching full Drive map from API. ---")
    all_drive_items_map = {}
    page_token = None
    while True:
        response = service.files().list(
            q="trashed=false", pageSize=1000,
            fields="nextPageToken, files(id, name, mimeType, parents)",
            pageToken=page_token
        ).execute()
        for item in response.get('files', []):
            all_drive_items_map[item['id']] = item
        page_token = response.get('nextPageToken', None)
        if not page_token: break
    
    try:
        # Cache the result for 10 minutes (600 seconds)
        sync_redis_client.set(cache_key, json.dumps(all_drive_items_map), ex=600)
    except Exception as e:
        print(f"--- Redis cache write error: {e} ---")

    return all_drive_items_map

def get_drive_folder_contents(user_email: str, folder_id: str, db: Session):
    """
    Fetches immediate children of a folder and calculates the sync status for any subfolders.
    """
    creds = _get_credentials_for_user(user_email)
    if not creds:
        return {"error": "User credentials not found."}

    try:
        service = build('drive', 'v3', credentials=creds)

        # Step 1: Get the master list of all currently synced file IDs for the user.
        synced_files_from_db = db.query(SyncedFile.file_id).filter(SyncedFile.user_email == user_email).all()
        synced_file_ids_set = {item[0] for item in synced_files_from_db}
        
        # Step 2: Use our new caching function to get the full Drive map efficiently.
        all_drive_items_map = _get_drive_map_from_cache_or_api(user_email, service)

        # The rest of the function (helper, logic) remains the same...
        def get_all_descendant_files(start_folder_id):
            # ... (no changes inside this helper)
            descendants = []
            queue = [start_folder_id]
            while queue:
                current_id = queue.pop(0)
                for item in all_drive_items_map.values():
                    if item.get('parents') and current_id in item['parents']:
                        if 'folder' in item['mimeType']:
                            queue.append(item['id'])
                        else:
                            descendants.append(item['id'])
            return descendants

        # Step 3: Fetch the immediate children of the requested folder_id.
        query = f"'{folder_id}' in parents and trashed=false"
        # ... (the rest of the function from here is unchanged)
        results = service.files().list(
            q=query, pageSize=1000,
            fields="files(id, name, mimeType)",
        ).execute()
        
        items_to_return = []
        for item in results.get('files', []):
            if 'folder' in item['mimeType']:
                descendant_files = get_all_descendant_files(item['id'])
                if not descendant_files:
                    item['sync_status'] = 'none'
                else:
                    selected_count = sum(1 for file_id in descendant_files if file_id in synced_file_ids_set)
                    if selected_count == len(descendant_files):
                        item['sync_status'] = 'checked'
                    elif selected_count > 0:
                        item['sync_status'] = 'indeterminate'
                    else:
                        item['sync_status'] = 'none'
            else:
                item['sync_status'] = 'checked' if item['id'] in synced_file_ids_set else 'none'
            
            items_to_return.append(item)

        items_to_return.sort(key=lambda x: (not 'folder' in x['mimeType'], x['name'].lower()))
        
        return {"items": items_to_return}

    except HttpError as error:
        print(f'An error occurred while fetching folder contents: {error}')
        return {"error": str(error)}


# 2. Update 'get_folder_descendant_files'
#    REPLACE the existing function with this refactored version.

def get_folder_descendant_files(user_email: str, folder_id: str):
    """
    Efficiently fetches a list of all descendant file IDs for a given folder using a cache.
    """
    creds = _get_credentials_for_user(user_email)
    if not creds:
        return {"error": "User credentials not found."}

    try:
        service = build('drive', 'v3', credentials=creds)

        # Use our new caching function to get the full Drive map efficiently.
        all_drive_items_map = _get_drive_map_from_cache_or_api(user_email, service)

        descendant_file_ids = []
        queue = [folder_id]
        while queue:
            current_id = queue.pop(0)
            for item in all_drive_items_map.values():
                if item.get('parents') and current_id in item['parents']:
                    if 'folder' in item['mimeType']:
                        queue.append(item['id'])
                    else:
                        descendant_file_ids.append(item['id'])
        
        return {"descendant_file_ids": descendant_file_ids}

    except HttpError as error:
        print(f'An error occurred while fetching descendants: {error}')
        return {"error": str(error)}