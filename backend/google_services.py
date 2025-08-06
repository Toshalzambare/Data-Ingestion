# --- REPLACE the entire content of google_services.py with this ---

import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv
import io
import tempfile
from googleapiclient.http import MediaIoBaseDownload
from ingest import ingest_file

# Imports for database access and decryption
from database import SessionLocal
from models import User
from security import decrypt_token
from qdrant_client import QdrantClient
from qdrant_client.http import models as rest
from minio import Minio

load_dotenv()

# Load Google client secrets from environment
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
qdrant_client_instance = QdrantClient(url="http://localhost:6333")
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"


def _parse_google_form(service, file_id, file_name):
    """Parses a Google Form's structure into a text file."""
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
    # Save the parsed content as a .txt file
    temp_file_path = os.path.join(temp_dir, f"{file_name}.txt")
    with open(temp_file_path, "w", encoding="utf-8") as f:
        f.write(content)
    return temp_file_path

def _parse_google_app_script(service, file_id, file_name):
    """Parses an App Script project's files into a single text file."""
    content = service.projects().getContent(scriptId=file_id).execute()
    full_script_content = f"App Script Project: {file_name}\n\n"
    for file in content.get('files', []):
        full_script_content += f"--- File: {file['name']}.{file['type'].lower()} ---\n"
        full_script_content += file.get('source', '')
        full_script_content += "\n\n"
        
    temp_dir = "temp_files"
    # Save the parsed content as a .txt file
    temp_file_path = os.path.join(temp_dir, f"{file_name}.txt")
    with open(temp_file_path, "w", encoding="utf-8") as f:
        f.write(full_script_content)
    return temp_file_path



def delete_drive_file_by_id(google_file_id: str, user_email: str):
    """
    Deletes a file's embeddings from Qdrant and its object from MinIO
    based on the Google Drive fileId.
    """
    print(f"--- Deleting file (ID: {google_file_id}) for user {user_email} ---")
    db = SessionLocal()
    try:
        # Find the file's info in Qdrant to get its name
        search_filter = rest.Filter(must=[
            rest.FieldCondition(key="metadata.google_file_id", match=rest.MatchValue(value=google_file_id)),
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
        ])
        # We only need one point to find the filename
        points, _ = qdrant_client_instance.scroll(collection_name=TEXT_COLLECTION_NAME, scroll_filter=search_filter, limit=1)
        
        if not points:
             points, _ = qdrant_client_instance.scroll(collection_name=MEDIA_COLLECTION_NAME, scroll_filter=search_filter, limit=1)

        if points:
            file_name = points[0].payload['metadata']['file_name']
            
            # Delete from Qdrant
            for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
                qdrant_client_instance.delete(collection_name=coll_name, points_selector=rest.FilterSelector(filter=search_filter))
            
            # Delete from MinIO
            minio_object_name = f"{user_email}/{file_name}"
            minio_client.remove_object("documents", minio_object_name)
            print(f"--- Successfully deleted {file_name} from all systems. ---")
            
    finally:
        db.close()


def perform_delta_drive_sync(user_email: str):
    """
    Performs a delta sync of a user's Google Drive using the last known change token.
    """
    creds = _get_credentials_for_user(user_email)
    if not creds: return

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == user_email).first()
        if not user or not user.google_drive_change_token:
            print(f"--- No change token found for {user_email}, cannot perform delta sync. ---")
            return

        service = build('drive', 'v3', credentials=creds)
        page_token = user.google_drive_change_token
        
        while page_token is not None:
            response = service.changes().list(pageToken=page_token, fields="nextPageToken, newStartPageToken, changes(fileId, removed, file(id, name, mimeType))").execute()
            for change in response.get('changes', []):
                if change.get('removed'):
                    delete_drive_file_by_id(change.get('fileId'), user_email)
                else:
                    file = change.get('file')
                    if file.get('mimeType') == 'application/vnd.google-apps.folder': continue
                    print(f"--- Delta sync: Found changed file: {file.get('name')} ---")
                    temp_path = download_google_drive_file(service, file.get('id'), file.get('name'))
                    ingest_file(temp_path, user_email, google_file_id=file.get('id'))
            
            if 'newStartPageToken' in response:
                user.google_drive_change_token = response.get('newStartPageToken')
                db.commit()
            page_token = response.get('nextPageToken', None)

        print(f"--- Delta sync complete for {user_email} ---")
        
    except HttpError as error:
        print(f'An error occurred during delta sync for {user_email}: {error}')
    finally:
        db.close()


# --- ADD this new helper function for downloading files ---
def download_google_drive_file(service, file_id, file_name):
    """
    Downloads, exports, or parses a file from Google Drive to a temporary local path.
    """
    export_mimetypes = {
        'application/vnd.google-apps.document': {'mimeType': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'extension': '.docx'},
        'application/vnd.google-apps.spreadsheet': {'mimeType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'extension': '.xlsx'},
        'application/vnd.google-apps.presentation': {'mimeType': 'application/vnd.openxmlformats-officedocument.presentationml.presentation', 'extension': '.pptx'},
        'application/vnd.google-apps.drawing': {'mimeType': 'image/svg+xml', 'extension': '.svg'}
    }
    
    file_metadata = service.files().get(fileId=file_id, fields='mimeType, name').execute()
    mime_type = file_metadata.get('mimeType')
    
    # Handle special parsable types first
    if mime_type == 'application/vnd.google-apps.form':
        return _parse_google_form(service, file_id, file_name)
    if mime_type == 'application/vnd.google-apps.script':
        return _parse_google_app_script(service, file_id, file_name)

    # Handle native Google types that need exporting
    base_name, _ = os.path.splitext(file_name)
    if mime_type in export_mimetypes:
        temp_filename = base_name + export_mimetypes[mime_type]['extension']
        request = service.files().export_media(fileId=file_id, mimeType=export_mimetypes[mime_type]['mimeType'])
    # Handle Colab notebooks and other standard files that can be downloaded directly
    else:
        # Ensure Colab notebooks get the right extension
        if mime_type == 'application/vnd.google-apps.colab':
            temp_filename = base_name + '.ipynb'
        else:
            temp_filename = file_name
        request = service.files().get_media(fileId=file_id)

    # Common download logic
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

# --- ADD this new function to perform the full sync ---
def perform_initial_drive_sync(user_email: str):
    """
    Performs a one-time, full sync of a user's Google Drive.
    """
    creds = _get_credentials_for_user(user_email)
    if not creds:
        print(f"Cannot perform initial sync for {user_email}, credentials not found.")
        return

    try:
        service = build('drive', 'v3', credentials=creds)
        page_token = None
        
        # Loop through all pages of results from the Drive API
        while True:
            results = service.files().list(
                q="trashed=false", # Exclude trashed files
                pageSize=100,
                fields="nextPageToken, files(id, name, mimeType)",
                pageToken=page_token
            ).execute()
            
            items = results.get('files', [])
            
            for item in items:
                # We skip folders for now, but could add logic here later
                if item.get('mimeType') == 'application/vnd.google-apps.folder':
                    continue

                print(f"Found file: {item['name']} ({item['id']})")
                try:
                    google_file_id = item['id']
                    file_name = item['name']
                    # Download the file to a temp path
                    temp_path = download_google_drive_file(service, item['id'], item['name'])
                    # Ingest the downloaded file using our existing pipeline
                    ingest_file(temp_path, user_email, google_file_id=google_file_id)
                except Exception as e:
                    print(f"!!!!!! FAILED to process file {item['name']}: {e} !!!!!!")
                finally:
                    # --- ADD THIS BLOCK to ensure cleanup ---
                    # This will run whether the try block succeeded or failed
                    if temp_path and os.path.exists(temp_path):
                        os.remove(temp_path)
                        print(f"--- Cleaned up temporary file: {os.path.basename(temp_path)} ---")
            page_token = results.get('nextPageToken', None)
            if page_token is None:
                break # Exit the loop when all pages have been processed

        # After the sync is complete, update the user's status in the DB
        db = SessionLocal()
        try:
            db_user = db.query(User).filter(User.email == user_email).first()
            if db_user:
                start_page_token_response = service.changes().getStartPageToken().execute()
                change_token = start_page_token_response.get('startPageToken')
                
                db_user.google_drive_change_token = change_token # Save the token
                db_user.is_initial_sync_complete = True
                db.commit()
                print(f"--- Initial sync complete for {user_email} ---")
        finally:
            db.close()

    except HttpError as error:
        print(f'An error occurred during initial sync for {user_email}: {error}')


def _get_credentials_for_user(user_email: str) -> Credentials | None:
    """
    Internal function to retrieve and build Google credentials for a user
    from the database.
    """
    db = SessionLocal()
    try:
        # Find the user in the database by their email
        db_user = db.query(User).filter(User.email == user_email).first()
        if not db_user or not db_user.encrypted_refresh_token:
            print(f"--- No refresh token found in DB for user {user_email} ---")
            return None

        # Decrypt the stored refresh token
        refresh_token = decrypt_token(db_user.encrypted_refresh_token)
        
        # Reconstruct the credentials object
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
    """Lists the user's 20 most recent files from Google Drive."""
    
    # Get the user's credentials from our database
    creds = _get_credentials_for_user(user_email)
    
    if not creds:
        return {"error": "User credentials not found or are invalid. Please try signing in again."}

    try:
        # Build the Google Drive API service object
        service = build('drive', 'v3', credentials=creds)
        
        # Call the Drive v3 API to list files
        results = service.files().list(
            pageSize=20, 
            fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
            orderBy="modifiedTime desc" # Show most recent files first
        ).execute()
        
        items = results.get('files', [])
        print(f"--- Successfully fetched {len(items)} files from Google Drive for {user_email} ---")
        return {"files": items}

    except HttpError as error:
        print(f'An error occurred while calling Drive API: {error}')
        return {"error": str(error)}

def ingest_single_drive_file(user_email: str, google_file_id: str):
    """Downloads and ingests a single file from Google Drive."""
    creds = _get_credentials_for_user(user_email)
    if not creds:
        print(f"Cannot ingest single file for {user_email}, credentials not found.")
        return

    try:
        service = build('drive', 'v3', credentials=creds)
        file_metadata = service.files().get(fileId=google_file_id, fields='id, name, mimeType').execute()
        file_name = file_metadata.get('name')
        
        print(f"--- Starting single file ingest: {file_name} ---")
        temp_path = None
        try:
            temp_path = download_google_drive_file(service, google_file_id, file_name)
            ingest_file(temp_path, user_email, google_file_id=google_file_id)
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
                print(f"--- Cleaned up temporary file: {os.path.basename(temp_path)} ---")

    except HttpError as error:
        print(f'An error occurred during single file ingest for {user_email}: {error}')