from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
import qdrant_client
import shutil
import os
import torch
from minio import Minio
from qdrant_client.http import models as rest
from fastapi.middleware.cors import CORSMiddleware
from sentence_transformers import SentenceTransformer
from transformers import CLIPProcessor, CLIPModel
from fastapi.responses import RedirectResponse
from google_auth import get_google_auth_url, get_google_tokens
from jose import jwt, JOSEError
from fastapi import Request, Response, Depends, HTTPException, status, Header
from datetime import datetime, timedelta, timezone
from google_services import list_drive_files,_get_credentials_for_user,watch_google_drive, get_all_drive_files,delete_drive_file_by_id,get_full_drive_tree
from database import create_db_and_tables
from sqlalchemy.orm import Session
from fastapi import Depends
from database import SessionLocal
from models import User, IngestionRule, SyncedFile, PendingUpdate
from security import encrypt_token
from googleapiclient.discovery import build
from celery_worker import (
    ingest_file_task, ingest_url_task,
    delta_drive_sync_task, ingest_single_drive_file_task,
    ingest_email_task,bulk_ingest_emails_task, bulk_desync_emails_task,
    sync_selection_task, apply_updates_task
)
from gmail_services import list_emails, delete_email_by_id
import asyncio
import redis.asyncio as redis
from sse_starlette.sse import EventSourceResponse
import uuid
from celery_worker import celery_app
from retrieval import decompose_query_with_llm, search_knowledge_hub, answer_from_focused_files
from llm_services import get_ollama_response
from ingest import publish_progress
from typing import List, Dict
import threading
import time

load_dotenv()

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "default_secret") 
ALGORITHM = "HS256"


# --- Define Constants and Models ---
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"
text_embedder_model = SentenceTransformer('all-MiniLM-L6-v2')
clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
qdrant_client_instance = qdrant_client.QdrantClient(url="http://localhost:6333")
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
redis_client = redis.from_url("redis://localhost:6379", encoding="utf-8", decode_responses=True)



app = FastAPI(title="Knowledge Hub API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.middleware("http")
async def refresh_session_middleware(request: Request, call_next):
    """
    This middleware checks for a valid session token on every request.
    If a valid token is found, it issues a new one with a refreshed
    expiry time, keeping the user logged in as long as they are active.
    """
    response = await call_next(request) # First, process the request
    
    try:
        token = request.cookies.get("session_token")
        if token:
            # Decode the existing token to ensure it's valid
            payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
            
            # Create a new payload with a refreshed expiration time
            payload['exp'] = datetime.now(timezone.utc) + timedelta(hours=2)
            
            # Encode the new token
            new_token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=ALGORITHM)
            
            # Set the new token in the response cookie
            response.set_cookie(
                key="session_token",
                value=new_token,
                httponly=True,
                secure=False, # Set to True in production with HTTPS
                samesite='lax',
                max_age=60*60*2
            )
    except (JOSEError, jwt.ExpiredSignatureError):
        # If the token is invalid or expired, do nothing.
        # The frontend will be redirected to login on its next protected request.
        pass
        
    return response

class Query(BaseModel): question: str
class FilenameRequest(BaseModel): filename: str
class AskRequest(BaseModel):
    question: str
    chat_history: list = []
    active_files: list = []

class StopSyncRequest(BaseModel):
    task_id: str | None = None
class UrlRequest(BaseModel):
    url: str
class Rule(BaseModel):
    rule_type: str
    value: str

class EmailStatusRequest(BaseModel):
    email_ids: list[str]

class SyncAllRequest(BaseModel):
    category: str

class UpdateSelectionRequest(BaseModel):
    selected_ids: List[str]
    selected_names: Dict[str, str]

class UpdateRequest(BaseModel):
    update_ids: List[int]

def get_clip_text_embedding(text):
    inputs = clip_processor(text=text, return_tensors="pt", padding=True)
    with torch.no_grad():
        outputs = clip_model.get_text_features(**inputs)
    return outputs[0].numpy().tolist()

def get_db():
    """Dependency to get a database session for a single request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def generate_final_answer(question: str, chat_history: list, context_chunks: list) -> str:
    if not context_chunks:
        return "I could not find any relevant documents to answer your question."

    context_str = ""
    for i, chunk in enumerate(context_chunks):
        context_str += f"--- Context Snippet {i+1} (from file: {chunk.payload['metadata']['file_name']}) ---\n"
        context_str += chunk.payload['page_content']
        context_str += "\n\n"

    # --- NEW: Pre-flight Relevance Check ---
    relevance_check_prompt = f"""
    Based ONLY on the provided context snippets, can you confidently answer the user's question?
    Respond with only the word "Yes" or "No".

    CONTEXT SNIPPETS:
    {context_str}

    USER QUESTION:
    "{question}"

    ANSWER (Yes or No):
    """
    
    relevance_response = get_ollama_response(relevance_check_prompt)

    if "no" in relevance_response.lower():
        # If the LLM deems the context irrelevant, provide a smarter fallback message.
        return "I found some potentially related documents, but they don't contain a specific answer to your question."
    
    # --- If the check passes, proceed with the original answer generation ---
    answer_prompt = f"""
    You are an intelligent assistant for a personal knowledge hub.
    Your task is to answer the user's question based ONLY on the provided context snippets.
    Do not use any outside knowledge. Be concise and directly answer the question.

    CONTEXT SNIPPETS:
    {context_str}

    USER QUESTION:
    "{question}"

    ANSWER:
    """
    return get_ollama_response(answer_prompt)

def get_current_user_optional(request: Request, db: Session = Depends(get_db)) -> dict | None:
    token = request.cookies.get("session_token")
    if not token:
        return None
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
        user_email = payload.get("sub")
        if not user_email:
            return None

        # --- ADD THE SAME DATABASE CHECK HERE ---
        user = db.query(User).filter(User.email == user_email).first()
        if not user:
            return None # If user not found, return None as if not logged in
            
        return {"email": user.email}
    except JOSEError:
        return None


# Change the function signature to accept a db session
def get_google_credentials(request: Request, db: Session = Depends(get_db)):
    """
    A dependency that verifies the user's JWT and reconstructs their
    Google credentials. To be used by any endpoint that needs to talk to Google APIs.
    """
    token = request.cookies.get("session_token")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
        user_email = payload.get("sub")
        if not user_email:
            raise HTTPException(status_code=401, detail="Invalid token payload")

        # --- ADD THIS DATABASE CHECK ---
        user = db.query(User).filter(User.email == user_email).first()
        if not user:
            # If user is not in the DB, the session is invalid.
            raise HTTPException(status_code=401, detail="User not found")
        
        return {"email": user.email}

    except JOSEError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )

# --- API Endpoints ---

@app.post("/sync/stop", tags=["Sync Control"])
def stop_sync(
    request: StopSyncRequest,
    current_user: dict = Depends(get_google_credentials),
    db: Session = Depends(get_db)
):
    """Stop sync and clean up all associated data."""
    user_email = current_user.get("email")
    task_id = request.task_id

    # Set the database flag first to signal cancellation
    user = db.query(User).filter(User.email == user_email).first()
    if user:
        user.sync_status = 'cancelling'
        db.commit()
        print(f"--- Set sync_status to 'cancelling' for user {user_email} ---")

    # If a specific task ID is provided, try to revoke it directly
    if task_id:
        print(f"--- Revoking task {task_id} ---")
        celery_app.control.revoke(task_id, terminate=True, signal='SIGTERM')
    
    # Cancel progress tracking
    from progress_tracker import progress_tracker
    progress_tracker.cancel_sync(user_email)
    
    # Get all active tasks for this user and revoke them
    inspect = celery_app.control.inspect()
    active_tasks = inspect.active()
    
    if active_tasks:
        for worker, tasks in active_tasks.items():
            for task in tasks:
                # Check if this task belongs to the current user
                # Tasks might have user_email in different positions based on task type
                task_args = task.get('args', [])
                task_kwargs = task.get('kwargs', {})
                
                # Check if user_email is in args or kwargs
                if (task_args and user_email in str(task_args)) or (task_kwargs and user_email in str(task_kwargs)):
                    print(f"--- Revoking user task: {task['id']} ({task.get('name', 'unknown')}) ---")
                    celery_app.control.revoke(task['id'], terminate=True, signal='SIGTERM')
    
    # Clean up any partially synced files that were in progress
    # This will be handled by the individual tasks checking the cancellation flag
    
    # Send immediate feedback to user
    publish_progress(user_email, 100, "Stopping sync and cleaning up...", is_done=False)
    
    # Reset sync status after a brief delay to allow tasks to clean up
    def reset_status():
        time.sleep(2)  # Give tasks time to clean up
        db_thread = SessionLocal()
        try:
            user_thread = db_thread.query(User).filter(User.email == user_email).first()
            if user_thread and user_thread.sync_status == 'cancelling':
                user_thread.sync_status = 'idle'
                db_thread.commit()
                publish_progress(user_email, 100, "Sync stopped and cleaned up.", is_done=True, event="refresh_ui")
        finally:
            db_thread.close()
    
    cleanup_thread = threading.Thread(target=reset_status)
    cleanup_thread.daemon = True
    cleanup_thread.start()
    
    return {"status": "success", "message": "Cancellation initiated. Cleaning up..."}



@app.post("/drive/trigger-sync", tags=["Google Drive"])
def trigger_sync(
    current_user: dict = Depends(get_google_credentials)
):
    """
    Manually triggers a delta sync for the logged-in user.
    """
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

    print(f"--- Manually triggering delta sync for user: {user_email} ---")
    task = delta_drive_sync_task.delay(user_email)
    return {"status": "success", "message": "Delta sync has been triggered.", "task_id": task.id}


@app.get("/settings/rules", tags=["Settings"])
def get_rules(
    current_user: dict = Depends(get_google_credentials), 
    db: Session = Depends(get_db)
):
    """Fetches all ingestion rules for the current user."""
    user_email = current_user.get("email")
    rules = db.query(IngestionRule).filter(IngestionRule.user_email == user_email).all()
    return {"rules": rules}

@app.post("/settings/rules", tags=["Settings"])
def create_rule(
    rule: Rule,
    current_user: dict = Depends(get_google_credentials),
    db: Session = Depends(get_db)
):
    """Creates a new ingestion rule for the current user."""
    user_email = current_user.get("email")
    
    # Prevent duplicate rules
    existing_rule = db.query(IngestionRule).filter_by(
        user_email=user_email, 
        rule_type=rule.rule_type, 
        value=rule.value
    ).first()
    
    if existing_rule:
        raise HTTPException(status_code=409, detail="This rule already exists.")

    db_rule = IngestionRule(
        user_email=user_email,
        rule_type=rule.rule_type,
        value=rule.value
    )
    db.add(db_rule)
    db.commit()
    db.refresh(db_rule)
    return db_rule

# We also need an endpoint to delete a rule
@app.delete("/settings/rules/{rule_id}", tags=["Settings"])
def delete_rule(
    rule_id: int,
    current_user: dict = Depends(get_google_credentials),
    db: Session = Depends(get_db)
):
    """Deletes an ingestion rule for the current user."""
    user_email = current_user.get("email")
    rule_to_delete = db.query(IngestionRule).filter_by(id=rule_id, user_email=user_email).first()
    
    if not rule_to_delete:
        raise HTTPException(status_code=404, detail="Rule not found or you do not have permission to delete it.")
        
    db.delete(rule_to_delete)
    db.commit()
    return {"status": "success", "message": "Rule deleted."}


@app.post("/google/notifications", tags=["Google Webhook"])
def google_notifications(
    db: Session = Depends(get_db), # Add the database dependency
    x_goog_channel_id: str = Header(None),
    x_goog_resource_state: str = Header(None)
):
    """
    Receives push notifications from Google, finds the user by channel ID,
    and triggers a delta sync.
    """
    print("--- Received Google Push Notification ---")
    print(f"Channel ID: {x_goog_channel_id} | State: {x_goog_resource_state}")
    
    # --- THIS IS THE NEW DATABASE LOOKUP ---
    if x_goog_channel_id:
        user_to_sync = db.query(User).filter(User.google_channel_id == x_goog_channel_id).first()
        
        if user_to_sync and x_goog_resource_state == "change":
            print(f"Triggering delta sync for user: {user_to_sync.email}")
            delta_drive_sync_task.delay(user_to_sync.email)
        elif not user_to_sync:
            print(f"--- WARNING: Received notification for unknown channel ID: {x_goog_channel_id} ---")

    return {"status": "received"}


@app.get("/progress/stream", tags=["Progress"])
async def progress_stream(current_user: dict = Depends(get_google_credentials)):
    """
    Streams ingestion progress updates to the client using SSE.
    """
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")

    async def event_generator():
        pubsub = redis_client.pubsub()
        # Subscribe to the user-specific progress channel
        await pubsub.subscribe(f"progress:{user_email}")
        try:
            while True:
                # Wait for a message from the channel
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=10)
                if message:
                    yield {"data": message['data']}
                await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            print(f"SSE connection closed for {user_email}")
            await pubsub.unsubscribe(f"progress:{user_email}")
            raise

    return EventSourceResponse(event_generator())

@app.on_event("startup")
def on_startup():
    create_db_and_tables()

@app.get("/login/google", tags=["Authentication"])
def google_login():
    """
    Redirects the user to Google's OAuth 2.0 consent screen.
    """
    auth_url = get_google_auth_url()
    return RedirectResponse(auth_url)

@app.post("/logout", tags=["Authentication"])
def logout(response: Response):
    """
    Logs the user out by clearing the session token cookie.
    """
    response.delete_cookie(key="session_token")
    return {"status": "success", "message": "Logged out"}


@app.get("/auth/google/callback", tags=["Authentication"])
def auth_google_callback(code: str, db: Session = Depends(get_db)):
    """
    Callback for Google OAuth. Gets user info, saves/updates the user in the DB,
    creates a session JWT, and redirects to the frontend.
    """
    # Get user info and tokens from Google
    user_info = get_google_tokens(code=code)
    user_email = user_info.get("email")
    
    if not user_email:
        raise HTTPException(status_code=400, detail="Email not found in Google response")

    # --- DATABASE LOGIC STARTS HERE ---
    
    # Check if the user already exists in our database
    db_user = db.query(User).filter(User.email == user_email).first()
    
    if db_user:
        print(f"--- User {user_email} found in DB. Updating tokens and triggering delta sync. ---")
        if user_info.get("refresh_token"):
            db_user.encrypted_refresh_token = encrypt_token(user_info["refresh_token"])
        db.commit() # Save the new token first
        
        # Trigger the delta sync for the returning user
        delta_drive_sync_task.delay(user_email)

        # renew the webhook subscription ---
        watch_google_drive(user_email)
    else:
       # --- THIS IS THE NEW PART FOR NEW USERS ---
        print(f"--- New user {user_email}. Creating DB record and triggering initial sync. ---")
        encrypted_token = None
        if user_info.get("refresh_token"):
            encrypted_token = encrypt_token(user_info["refresh_token"])

        db_user = User(
            email=user_email,
            name=user_info.get("name"),
            encrypted_refresh_token=encrypted_token,
            is_initial_sync_complete=False # Start with sync as incomplete
        )
        db.add(db_user)
        db.commit() # Commit first to ensure user exists
        
        ## Trigger the initial sync task in the background
       # initial_drive_sync_task.delay(user_email)  

    db.refresh(db_user)
    
    # --- DATABASE LOGIC ENDS HERE ---

    # Create the session token (JWT)
    jwt_payload = {
        "sub": db_user.email,
        "name": db_user.name,
        "picture": user_info.get("picture"),
        "exp": datetime.now(timezone.utc) + timedelta(hours=2)
    }
    session_jwt = jwt.encode(jwt_payload, JWT_SECRET_KEY, algorithm=ALGORITHM)
    
    # Create the redirect response and set the cookie
    redirect_response = RedirectResponse(url="http://localhost:3000")
    redirect_response.set_cookie(
        key="session_token", 
        value=session_jwt,
        httponly=True,
        secure=False,
        samesite='lax',
        max_age=60*60*2
    )
    
    return redirect_response

@app.get("/drive/files", tags=["Google Drive"])
def get_drive_files(google_creds: dict = Depends(get_google_credentials)):
    """
    Lists files from the authenticated user's Google Drive.
    """
    user_email = google_creds.get("email")
    files = list_drive_files(user_email=user_email)
    return files

# @app.get("/drive/synced-files", tags=["Google Drive"])
# def get_synced_drive_files(current_user: dict = Depends(get_google_credentials)):
#     """
#     Gets a list of all Google Drive files that have been synced for the
#     currently logged-in user.
#     """
#     user_email = current_user.get("email")
#     if not user_email:
#         raise HTTPException(status_code=401, detail="Could not validate credentials")

#     # This filter will find all vector points that belong to the current user
#     # AND have a 'google_file_id', indicating they came from Google Drive.
#     user_drive_filter = rest.Filter(must=[
#         rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
#         # This clause checks that the 'google_file_id' key exists and is not null/empty.
#         rest.Filter(
#             must_not=[
#                 # CHANGE 'IsEmpty' to 'PayloadField' on the next line
#                 rest.IsEmptyCondition(is_empty=rest.PayloadField(key="metadata.google_file_id"))
#             ]
#         )
#     ])
#     # --- END REPLACEMENT ---

#     try:
#         # We need to scan both collections
#         text_points, _ = qdrant_client_instance.scroll(
#             collection_name=TEXT_COLLECTION_NAME, scroll_filter=user_drive_filter, limit=10000
#         )
#         media_points, _ = qdrant_client_instance.scroll(
#             collection_name=MEDIA_COLLECTION_NAME, scroll_filter=user_drive_filter, limit=10000
#         )

#         all_points = text_points + media_points
        
#         # We use a dictionary to get a unique list of files based on their Google fileId.
#         unique_files = {}
#         for point in all_points:
#             metadata = point.payload.get("metadata", {})
#             file_id = metadata.get("google_file_id")
#             if file_id and file_id not in unique_files:
#                 unique_files[file_id] = {
#                     "id": file_id,
#                     "name": metadata.get("file_name"),
#                     "type": metadata.get("content_type", "document") # We can use this for icons later
#                 }
        
#         # Return the unique files as a list
#         return {"files": list(unique_files.values())}

#     except Exception as e:
#         print(f"ERROR getting synced files for user {user_email}: {e}")
#         raise HTTPException(status_code=500, detail="Error retrieving synced files.")


# # In backend/main.py

# # In backend/main.py

@app.get("/drive/synced-tree/{folder_id}", tags=["Google Drive"])
def get_synced_drive_tree(folder_id: str, current_user: dict = Depends(get_google_credentials), db: Session = Depends(get_db)):
    user_email = current_user.get("email")
    creds = _get_credentials_for_user(user_email)
    if not creds: raise HTTPException(status_code=404, detail="User credentials not found.")

    try:
        # Step 1: Get the set of all synced file IDs from our database
        synced_files_from_db = db.query(SyncedFile.file_id).filter(SyncedFile.user_email == user_email).all()
        synced_file_ids = {item[0] for item in synced_files_from_db}

        if not synced_file_ids:
            return {"files": []}

        # Step 2: Fetch ALL files and folders from Google Drive to build a complete map
        service = build('drive', 'v3', credentials=creds)
        all_drive_items = []
        page_token = None
        while True:
            response = service.files().list(
                q="trashed=false", pageSize=1000,
                fields="files(id, name, mimeType, parents)",
                pageToken=page_token
            ).execute()
            all_drive_items.extend(response.get('files', []))
            page_token = response.get('nextPageToken', None)
            if not page_token: break
        
        item_map = {item['id']: item for item in all_drive_items}
        
        # Step 3: Determine the necessary items (synced files + their parent folders)
        items_to_include = set()
        for file_id in synced_file_ids:
            if file_id in item_map:
                items_to_include.add(file_id)
                current_item = item_map[file_id]
                while current_item and current_item.get('parents'):
                    parent_id = current_item['parents'][0]
                    if parent_id in item_map:
                        items_to_include.add(parent_id)
                        current_item = item_map[parent_id]
                    else: break

        # Step 4: Filter the original list, add sync status, and build the tree
        filtered_items = [item for item in all_drive_items if item['id'] in items_to_include]
        for item in filtered_items:
            item['is_synced'] = item['id'] in synced_file_ids
            item['children'] = [] # Initialize children list

        # Assemble the parent-child relationships for the filtered items
        root_items = []
        filtered_item_map = {item['id']: item for item in filtered_items}
        for item in filtered_items:
            if item.get('parents'):
                parent_id = item['parents'][0]
                if parent_id in filtered_item_map:
                    filtered_item_map[parent_id]['children'].append(item)
                else:
                    root_items.append(item)
            else:
                root_items.append(item)

        # Step 5: Return the correct part of the tree
        if folder_id == 'root':
            return {"files": root_items}
        elif folder_id in filtered_item_map:
            return {"files": filtered_item_map[folder_id]['children']}
        else:
            return {"files": []}

    except Exception as e:
        print(f"ERROR getting synced drive tree for user {user_email}: {e}")
        raise HTTPException(status_code=500, detail="Error retrieving drive tree.")

# @app.get("/drive/tree/{folder_id}", tags=["Google Drive"])
# def get_drive_tree(folder_id: str, current_user: dict = Depends(get_google_credentials)):
#     user_email = current_user.get("email")
#     if not user_email:
#         raise HTTPException(status_code=401, detail="Could not validate credentials")

#     try:
#         # Step 1: Get the set of all synced file IDs from Qdrant
#         user_drive_filter = rest.Filter(must=[
#             rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
#             rest.Filter(must_not=[rest.IsEmptyCondition(is_empty=rest.PayloadField(key="metadata.google_file_id"))])
#         ])
#         text_points, _ = qdrant_client_instance.scroll(collection_name=TEXT_COLLECTION_NAME, scroll_filter=user_drive_filter, limit=10000, with_payload=["metadata.google_file_id"])
#         media_points, _ = qdrant_client_instance.scroll(collection_name=MEDIA_COLLECTION_NAME, scroll_filter=user_drive_filter, limit=10000, with_payload=["metadata.google_file_id"])
#         synced_file_ids = {p.payload["metadata"]["google_file_id"] for p in text_points + media_points}

#         # Step 2: Get all files and folders from Google Drive at once
#         creds = _get_credentials_for_user(user_email)
#         if not creds: raise HTTPException(status_code=404, detail="User credentials not found.")
#         service = build('drive', 'v3', credentials=creds)
        
#         all_drive_items = []
#         page_token = None
#         while True:
#             response = service.files().list(
#                 q="trashed=false", pageSize=1000,
#                 fields="nextPageToken, files(id, name, mimeType, parents)", pageToken=page_token
#             ).execute()
#             all_drive_items.extend(response.get('files', []))
#             page_token = response.get('nextPageToken', None)
#             if page_token is None: break

#         # Step 3: Build the tree structure and calculate sync status
#         item_map = {item['id']: item for item in all_drive_items}
#         for item in item_map.values():
#             item['children'] = []
#             is_folder = 'folder' in item['mimeType']
#             item['is_synced'] = not is_folder and item['id'] in synced_file_ids

#         root_items = []
#         for item in item_map.values():
#             # An item is in the root if its parent is not in our map of items
#             if item.get('parents'):
#                 parent_id = item['parents'][0]
#                 if parent_id in item_map:
#                     item_map[parent_id]['children'].append(item)
#                 else: # Parent is not in the map, so it's a root-level shared file/folder
#                     root_items.append(item)
#             else: # No parent means it's a root item
#                 root_items.append(item)
        
#         # This function recursively determines a folder's sync status
#         def calculate_folder_status(folder):
#             if 'folder_status_calculated' in folder: return folder['is_synced']
            
#             is_fully_synced = True
#             for child in folder['children']:
#                 is_child_synced = False
#                 if 'folder' in child['mimeType']:
#                     is_child_synced = calculate_folder_status(child)
#                 else:
#                     is_child_synced = child['is_synced']
                
#                 if not is_child_synced:
#                     is_fully_synced = False
            
#             folder['is_synced'] = is_fully_synced
#             folder['folder_status_calculated'] = True
#             return is_fully_synced

#         # Calculate status for all top-level folders
#         for item in root_items:
#             if 'folder' in item['mimeType']:
#                 calculate_folder_status(item)

#         # Find and return the children of the requested folder_id
#         if folder_id == 'root':
#             return {"files": root_items}
#         elif folder_id in item_map:
#             for child_folder in item_map[folder_id]['children']:
#                 if 'folder' in child_folder['mimeType']:
#                     calculate_folder_status(child_folder)
#             return {"files": item_map[folder_id]['children']}
#         else:
#             return {"files": []}

#     except Exception as e:
#         print(f"ERROR getting drive tree for user {user_email}, folder {folder_id}: {e}")
#         raise HTTPException(status_code=500, detail="Error retrieving drive tree.")

@app.post("/drive/files/{google_file_id}/ingest", tags=["Google Drive"])
def ingest_drive_file(google_file_id: str, current_user: dict = Depends(get_google_credentials)):
    """Triggers the ingestion of a single Google Drive file."""
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    task = ingest_single_drive_file_task.delay(user_email, google_file_id)
    return {"status": "acknowledged", "message": "File ingestion has started.", "task_id": task.id}

@app.delete("/drive/files/{google_file_id}", tags=["Google Drive"])
def desync_drive_file(google_file_id: str, current_user: dict = Depends(get_google_credentials)):
    """De-syncs (deletes) a single Google Drive file from our system."""
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
        
    try:
        delete_drive_file_by_id(google_file_id, user_email)
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete file: {e}")



@app.get("/users/me", tags=["Users"])
def get_current_user(request: Request, db: Session = Depends(get_db)):
    """
    Checks the session cookie and returns the current user's data,
    including their initial sync status.
    """
    token = request.cookies.get("session_token")
    if not token:
        return {"error": "Not authenticated"}
    
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
        user_email = payload.get("sub")
        if not user_email:
            return {"error": "Invalid token payload"}

        user = db.query(User).filter(User.email == user_email).first()
        if not user:
            return {"error": "Not authenticated"}
            
        return {
            "email": user.email, 
            "name": user.name, 
            "picture": payload.get('picture'),
            "is_initial_sync_complete": user.is_initial_sync_complete
        }
        
    except JOSEError:
        return {"error": "Invalid token"}
    


@app.get("/sources")
def get_sources(current_user: dict | None = Depends(get_current_user_optional)):
    if not current_user or not current_user.get("email"):
        return {"sources": []}

    user_email = current_user["email"]
    
    # --- THIS FILTER IS NOW MORE SPECIFIC ---
    # It finds points that belong to the user AND where the 'google_file_id' key is MISSING.
    # This correctly isolates manually uploaded files.
    user_manual_uploads_filter = rest.Filter(
        must=[
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
            rest.IsEmptyCondition(is_empty=rest.PayloadField(key="metadata.google_file_id")),
            rest.IsEmptyCondition(is_empty=rest.PayloadField(key="metadata.parent_email_id"))
        ],
        must_not=[
            rest.FieldCondition(key="metadata.source_type", match=rest.MatchValue(value="email"))
        ]
    )

    try:
        # Use the new, more specific filter
        text_points, _ = qdrant_client_instance.scroll(
            collection_name=TEXT_COLLECTION_NAME, 
            scroll_filter=user_manual_uploads_filter,
            limit=10000, 
            with_payload=True
        )
        media_points, _ = qdrant_client_instance.scroll(
            collection_name=MEDIA_COLLECTION_NAME, 
            scroll_filter=user_manual_uploads_filter,
            limit=10000, 
            with_payload=True
        )

        text_files = { p.payload['metadata']['file_name'] for p in text_points }
        media_files = { p.payload['metadata']['file_name'] for p in media_points }
        
        unique_filenames = text_files.union(media_files)
        return {"sources": sorted(list(unique_filenames))}
        
    except Exception as e:
        print(f"ERROR in /sources endpoint for user {user_email}: {e}")
        return {"sources": []}

@app.post("/ingest_url", summary="Ingest content from a URL")
def ingest_from_url(
    request: UrlRequest,
    current_user: dict = Depends(get_google_credentials)
):
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

    # Pass the user's email to the Celery task
    task = ingest_url_task.delay(request.url, user_email)
    
    return {"status": "success", "url": request.url, "task_id": task.id}

@app.post("/upload")
def upload_document(
    file: UploadFile = File(...),
    # Use our dependency to get the logged-in user's identity
    current_user: dict = Depends(get_google_credentials)
):
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

    temp_dir = "temp_files"
    os.makedirs(temp_dir, exist_ok=True)
    temp_file_path = os.path.join(temp_dir, file.filename)
    
    with open(temp_file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    # Pass the user's email to the Celery task
    task = ingest_file_task.delay(temp_file_path, user_email)
    return {"status": "success", "filename": file.filename, "task_id": task.id}


@app.post("/delete")
def delete_document(
    request: FilenameRequest,
    current_user: dict = Depends(get_google_credentials) # Use the strict dependency
):
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    filename_to_delete = request.filename
    
    try:
        # 1. User-specific deletion from Qdrant
        user_file_filter = rest.Filter(must=[
            rest.FieldCondition(key="metadata.file_name", match=rest.MatchValue(value=filename_to_delete)),
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))
        ])
        for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
            qdrant_client_instance.delete(
                collection_name=coll_name,
                points_selector=rest.FilterSelector(filter=user_file_filter)
            )

        # 2. User-specific deletion from MinIO
        minio_object_name = f"{user_email}/{filename_to_delete}"
        minio_client.remove_object("documents", minio_object_name)
        
        print(f"--- Successfully deleted '{filename_to_delete}' for user {user_email} ---")

    except Exception as e:
        print(f"Error during delete for user {user_email}: {e}")
        raise HTTPException(status_code=500, detail="Error during file deletion.")
    publish_progress(user_email, 100, f"'{filename_to_delete}' deleted successfully.", is_done=True, event="refresh_ui")
    return {"status": "success", "deleted_filename": filename_to_delete}

@app.get("/tags", tags=["Metadata"])
def get_user_tags(current_user: dict = Depends(get_google_credentials)):
    """
    Retrieves a unique, aggregated list of all 'KeyTopics' and 'ProjectNames'
    extracted from the user's ingested documents.
    """
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not validate credentials")

    print(f"--- Fetching aggregated tags for user: {user_email} ---")

    # Use two sets to automatically handle uniqueness
    all_topics = set()
    all_projects = set()

    try:
        # 1. Build a filter to get all documents for only the current user
        user_filter = rest.Filter(
            must=[rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))]
        )

        # 2. Scroll through all points in the text collection for this user
        # We only request the specific metadata fields we need for efficiency.
        points, _ = qdrant_client_instance.scroll(
            collection_name=TEXT_COLLECTION_NAME,
            scroll_filter=user_filter,
            limit=10000, # Set a high limit to get all docs
            with_payload=["metadata.KeyTopics", "metadata.ProjectNames"]
        )

        # 3. Aggregate the topics and projects from the metadata of each document
        for point in points:
            metadata = point.payload.get("metadata", {})
            
            # Use .update() to add all items from the list to the set
            if metadata.get("KeyTopics"):
                all_topics.update(metadata["KeyTopics"])
            if metadata.get("ProjectNames"):
                all_projects.update(metadata["ProjectNames"])
        
        # 4. Return the sorted lists
        return {
            "key_topics": sorted(list(all_topics)),
            "project_names": sorted(list(all_projects))
        }

    except Exception as e:
        print(f"!!!!!! ERROR fetching tags for user {user_email}: {e} !!!!!!")
        raise HTTPException(status_code=500, detail="Error retrieving tags.")


@app.post("/ask")
def ask_question(
    request: AskRequest,
    current_user: dict = Depends(get_google_credentials)
):
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not validate credentials")

    # --- NEW: ROUTING LOGIC ---
    # This 'if' block is the core of our new router.
    if request.active_files:
        # --- PATH 1: FOCUS MODE ---
        # If the user has files in their focus tray, we use the new direct RAG function.
        response_data = answer_from_focused_files(
            question=request.question,
            chat_history=request.chat_history,
            active_files=request.active_files,
            user_email=user_email
        )
    else:
        # --- PATH 2: DISCOVERY MODE ---
        # If the focus tray is empty, we use the original advanced search pipeline.
        print(f"--- Received question: '{request.question}' from user: {user_email} ---")
        
        decomposed_query = decompose_query_with_llm(request.question, request.chat_history)
        print(f"--- Decomposed Query: {decomposed_query} ---")
        
        semantic_text = decomposed_query.get("semantic_content", request.question)
        query_vector = text_embedder_model.encode(semantic_text).tolist()

        retrieved_chunks = search_knowledge_hub(
            query_text_for_reranking=semantic_text,
            query_vector=query_vector,
            user_email=user_email,
            metadata_filters=decomposed_query.get("metadata_filters", {})
            # We don't pass active_files here because it's empty
        )
        print(f"--- Retrieved {len(retrieved_chunks)} chunks for user {user_email} after re-ranking. ---")
        
        final_answer = generate_final_answer(request.question, request.chat_history, retrieved_chunks)

        response_data = {
            "answer": final_answer,
            "results": [chunk.payload for chunk in retrieved_chunks]
        }
    
    return response_data



@app.get("/emails/list/{category}", tags=["Gmail"])
def get_email_list(category: str, page_token: str = None, current_user: dict = Depends(get_google_credentials)):
    """
    Fetches a list of email headers for a given category (e.g., INBOX, SPAM).
    """
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    return list_emails(user_email=user_email, category=category.upper(), page_token=page_token)

@app.post("/emails/{message_id}/ingest", tags=["Gmail"])
def schedule_email_ingest(message_id: str, current_user: dict = Depends(get_google_credentials)):
    """
    Schedules a background task to ingest a single email and its attachments.
    """
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

    # This calls the Celery task that we will create in the next step.
    task = ingest_email_task.delay(user_email, message_id)
    return {"status": "success", "message": "Email ingestion has been scheduled.", "task_id": task.id}


@app.post("/emails/status", tags=["Gmail"])
def get_email_statuses(request: EmailStatusRequest, current_user: dict = Depends(get_google_credentials)):
    """
    Checks which of the given email IDs are already synced for the user.
    """
    user_email = current_user.get("email")
    synced_ids = set()
    
    # Query Qdrant for points that match the user's email and any of the provided IDs
    points, _ = qdrant_client_instance.scroll(
        collection_name=TEXT_COLLECTION_NAME,
        scroll_filter=rest.Filter(must=[
        rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
        rest.FieldCondition(key="metadata.email_id", match=rest.MatchAny(any=request.email_ids)) 
    ]),
        limit=len(request.email_ids),
        with_payload=["metadata.email_id"]
    )
    
    for point in points:
        synced_ids.add(point.payload["metadata"]["email_id"])
        
    return {"synced_ids": list(synced_ids)}

@app.delete("/emails/{message_id}", tags=["Gmail"])
def desync_email(message_id: str, current_user: dict = Depends(get_google_credentials)):
    """
    De-syncs an email and its attachments from the system.
    """
    user_email = current_user.get("email")
    return delete_email_by_id(user_email, message_id)

@app.post("/emails/sync-all", tags=["Gmail"])
def schedule_sync_all(request: SyncAllRequest, current_user: dict = Depends(get_google_credentials)):
    user_email = current_user.get("email")
    task = bulk_ingest_emails_task.delay(user_email, request.category)
    return {"status": "success", "message": "Bulk email sync has been scheduled.", "task_id": task.id}

@app.post("/emails/desync-all", tags=["Gmail"])
def schedule_desync_all(current_user: dict = Depends(get_google_credentials)):
    user_email = current_user.get("email")
    task = bulk_desync_emails_task.delay(user_email)
    return {"status": "success", "message": "Bulk email de-sync has been scheduled.", "task_id": task.id}

@app.get("/drive/full-tree", tags=["Drive Management"])
def list_full_drive_tree(current_user: dict = Depends(get_google_credentials)):
     user_email = current_user.get("email")
     return get_full_drive_tree(user_email=user_email)

@app.get("/drive/synced-selection", tags=["Drive Management"])
def get_synced_selection(current_user: dict = Depends(get_google_credentials), db: Session = Depends(get_db)):
    user_email = current_user.get("email")
    synced_files = db.query(SyncedFile.file_id).filter(SyncedFile.user_email == user_email).all()
    synced_file_ids = [item[0] for item in synced_files]
    return {"synced_file_ids": synced_file_ids}

@app.post("/drive/update-selection", tags=["Drive Management"])
def update_synced_selection(
    request: UpdateSelectionRequest, 
    current_user: dict = Depends(get_google_credentials),
    db: Session = Depends(get_db) # Add DB session dependency
):
    user_email = current_user.get("email")
    
    # Perform the calculation synchronously to get an immediate task count.
    # This is fast because it's just a database query.
    current_synced_files = db.query(SyncedFile).filter(SyncedFile.user_email == user_email).all()
    current_synced_ids = {file.file_id for file in current_synced_files}
    new_selection_ids = set(request.selected_ids)

    ids_to_add = new_selection_ids - current_synced_ids
    ids_to_remove = current_synced_ids - new_selection_ids
    total_tasks = len(ids_to_add) + len(ids_to_remove)

    # Now, dispatch the background task.
    if total_tasks > 0:
        print(f"Dispatching sync_selection_task for {user_email} with {total_tasks} tasks")
        task = sync_selection_task.delay(user_email, request.selected_ids, request.selected_names)
        print(f"Task dispatched with ID: {task.id}")
        
        # Return the total count and task ID to the frontend immediately.
        return {
            "status": "success", 
            "message": "File selection update has started.", 
            "total_tasks": total_tasks,
            "task_id": task.id
        }
    else:
        return {
            "status": "success", 
            "message": "No changes to sync.", 
            "total_tasks": 0
        }

@app.get("/drive/pending-updates-count", tags=["Drive Management"])
def get_pending_updates_count(current_user: dict = Depends(get_google_credentials), db: Session = Depends(get_db)):
    user_email = current_user.get("email")
    count = db.query(PendingUpdate).filter(PendingUpdate.user_email == user_email).count()
    return {"count": count}

@app.get("/drive/pending-updates", tags=["Drive Management"])
def get_pending_updates(current_user: dict = Depends(get_google_credentials), db: Session = Depends(get_db)):
    user_email = current_user.get("email")
    updates = db.query(PendingUpdate).filter(PendingUpdate.user_email == user_email).all()
    return {"updates": updates}

@app.post("/drive/apply-updates", tags=["Drive Management"])
def apply_pending_updates(request: UpdateRequest, current_user: dict = Depends(get_google_credentials), db: Session = Depends(get_db)):
    user_email = current_user.get("email")
    updates_to_process = db.query(PendingUpdate).filter(
       PendingUpdate.user_email == user_email,
       PendingUpdate.id.in_(request.update_ids)
    ).count()

    if updates_to_process > 0:
       apply_updates_task.delay(user_email, request.update_ids)
    return {"status": "success", "total_tasks": updates_to_process}

@app.post("/drive/ignore-updates", tags=["Drive Management"])
def ignore_pending_updates(request: UpdateRequest, current_user: dict = Depends(get_google_credentials), db: Session = Depends(get_db)):
    user_email = current_user.get("email")
    
    # Delete the specified pending updates from the database
    db.query(PendingUpdate).filter(
        PendingUpdate.user_email == user_email,
        PendingUpdate.id.in_(request.update_ids)
    ).delete(synchronize_session=False)
    
    db.commit()
    return {"status": "success", "message": "Selected updates have been ignored."}

@app.get("/")
def read_root():
    return {"message": "Welcome to the Knowledge Hub API"}


