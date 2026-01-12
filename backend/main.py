"""
RAG Knowledge Hub - Main FastAPI Application

This is the main entry point for the backend API.
"""

from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
import qdrant_client
import shutil
import torch
from minio import Minio
from qdrant_client.http import models as rest
from fastapi.middleware.cors import CORSMiddleware
from sentence_transformers import SentenceTransformer
from transformers import CLIPProcessor, CLIPModel
from fastapi.responses import RedirectResponse
from jose import jwt, JOSEError
from fastapi import Request, Response, Depends, HTTPException, status, Header
from datetime import datetime, timedelta, timezone
from google_services import list_drive_files, _get_credentials_for_user, watch_google_drive, get_all_drive_files, delete_drive_file_by_id, get_full_drive_tree
from auth_dependencies import (
    get_current_user_dependency,
    get_gmail_credentials,
    get_google_drive_credentials,
    get_service_credentials
)
from database import create_db_and_tables
from sqlalchemy.orm import Session
from sqlalchemy import func
from fastapi import Depends
from database import SessionLocal
from models import User, IngestionRule, SyncedFile, PendingUpdate, ChatSession, ChatMessage, ChatCitation, SharedChat, FocusTemplate, ShareLink, ShareAccessLog, ShareComment, FocusSession, Connector
from security import encrypt_token
from googleapiclient.discovery import build
from celery_worker import (
    ingest_file_task, ingest_url_task,
    delta_drive_sync_task, delta_onedrive_sync_task, ingest_single_drive_file_task,
    ingest_single_onedrive_file_task, onedrive_sync_selection_task,
    apply_onedrive_updates_task,
    ingest_email_task, bulk_ingest_emails_task, bulk_desync_emails_task,
    sync_selection_task, apply_updates_task
)
from gmail_services import list_emails, delete_email_by_id
import asyncio
import redis.asyncio as redis
from sse_starlette.sse import EventSourceResponse
import uuid
from celery_worker import celery_app
from retrieval import decompose_query_with_llm, search_knowledge_hub
from retrieval_v2 import (
    llm_powered_file_search,
    answer_general_knowledge_base,
    answer_from_focused_files,
    get_file_preview_with_highlights
)
from llm_services import get_llm_response
from ingest import publish_progress, init_qdrant
from typing import List, Dict, Optional
from datetime import datetime as dt
import threading
import time
from fastapi.responses import StreamingResponse, HTMLResponse, Response
import io
import json
from share_links import ShareLinkService
from export_service import ExportService

# Import centralized configuration
from config import settings

# Import production features (uncomment for production)
# from monitoring import MonitoringMiddleware, MetricsCollector, ErrorTracker
# from health_checks import router as health_router
# from rate_limiting import RateLimitMiddleware
# from feature_flags import FeatureFlagManager
# from cache_manager import CacheManager
# from circuit_breaker import CircuitBreaker

# JWT Configuration from centralized settings
JWT_SECRET_KEY = settings.jwt_secret_key
ALGORITHM = settings.jwt_algorithm


# --- Define Constants and Models ---
TEXT_COLLECTION_NAME = settings.text_collection_name
MEDIA_COLLECTION_NAME = settings.media_collection_name

# Initialize ML models
text_embedder_model = SentenceTransformer('all-MiniLM-L6-v2')
clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")

# Initialize service clients using centralized config
qdrant_client_instance = qdrant_client.QdrantClient(url=settings.qdrant_url)
minio_client = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_access_key,
    secret_key=settings.minio_secret_key,
    secure=settings.minio_secure
)
redis_client = redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)

if __name__ == "__main__":
    init_qdrant()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug
)

# Initialize production features (uncomment for production)
# metrics_collector = MetricsCollector()
# error_tracker = ErrorTracker()
# feature_flags = FeatureFlagManager()
# cache_manager = CacheManager()
# circuit_breaker = CircuitBreaker()

# Add production middleware (uncomment for production)
# app.add_middleware(MonitoringMiddleware, metrics_collector=metrics_collector)
# app.add_middleware(RateLimitMiddleware)

# CORS middleware using centralized config
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# Include authentication routes
from auth_routes import router as auth_router
app.include_router(auth_router)

# Include OneDrive routes
from onedrive_routes import router as onedrive_router
app.include_router(onedrive_router)

# Include health check routes
from health_checks import router as health_router
app.include_router(health_router)


# Simple health endpoint for Docker health checks (does not require DB)
@app.get("/health")
async def simple_health_check():
    """
    Simple health check endpoint for Docker/load balancer health checks.
    This endpoint is fast and doesn't check external dependencies.
    """
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version
    }

@app.middleware("http")
async def refresh_session_middleware(request: Request, call_next):
    """
    This middleware checks for a valid session token on every request.
    If a valid token is found, it issues a new one with a refreshed
    expiry time, keeping the user logged in as long as they are active.
    """
    response = await call_next(request) # First, process the request
    
    # Skip token refresh for logout requests
    if request.url.path == "/logout" or request.url.path == "/auth/logout":
        return response
    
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
    session_id: Optional[int] = None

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

# Chat-related Pydantic models
class ChatCitationResponse(BaseModel):
    id: int
    file_name: str
    source_url: Optional[str] = None
    chunk_content: Optional[str] = None

    class Config:
        from_attributes = True

class ChatMessageResponse(BaseModel):
    id: int
    content: str
    sender: str
    timestamp: dt
    message_type: str
    citations: List[ChatCitationResponse] = []

    class Config:
        from_attributes = True

class ChatSessionResponse(BaseModel):
    id: int
    title: str
    created_at: dt
    updated_at: dt
    mode: str
    focus_sessions: Optional[List[Dict]] = None

    class Config:
        from_attributes = True

class ChatSessionWithMessagesResponse(BaseModel):
    id: int
    title: str
    created_at: dt
    updated_at: dt
    mode: str
    focus_sessions: Optional[List[Dict]] = None
    messages: List[ChatMessageResponse] = []

    class Config:
        from_attributes = True

class CreateChatSessionRequest(BaseModel):
    title: Optional[str] = "New Conversation"
    mode: str = "general"  # 'general' or 'research'

class UpdateChatSessionRequest(BaseModel):
    title: Optional[str] = None

class CreateChatMessageRequest(BaseModel):
    content: str
    sender: str  # 'user' or 'assistant'
    message_type: str = "text"
    citations: Optional[List[Dict]] = None  # List of citation objects

class FilePreviewRequest(BaseModel):
    file_id: str
    chunk_text: Optional[str] = None
    context_lines: int = 5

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

# DEPRECATED: This should be replaced with optional authentication from auth_service
def get_current_user_optional(request: Request, db: Session = Depends(get_db)):
    """Optional authentication - returns User object or None"""
    from auth_service import AuthService
    try:
        return AuthService.get_current_user(request, db)
    except:
        return None


# DEPRECATED: Using service-specific dependencies from auth_dependencies.py
# def get_google_credentials(request: Request, db: Session = Depends(get_db)):
#     """
#     DEPRECATED - This function has been replaced by service-specific dependencies:
#     - get_current_user_dependency: For general authentication
#     - get_gmail_credentials: For Gmail-specific endpoints
#     - get_google_drive_credentials: For Google Drive-specific endpoints
#     
#     The old implementation is preserved here for reference but should not be used.
#     """
#     pass

# --- API Endpoints ---

@app.post("/sync/stop", tags=["Sync Control"])
def stop_sync(
    request: StopSyncRequest,
    current_user: dict = Depends(get_google_drive_credentials),
    db: Session = Depends(get_db)
):
    """Stop sync and clean up all associated data."""
    user_email = current_user['email']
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
    current_user: dict = Depends(get_google_drive_credentials)
):
    """
    Manually triggers a delta sync for the logged-in user.
    """
    user_email = current_user['email']
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

    print(f"--- Manually triggering delta sync for user: {user_email} ---")
    task = delta_drive_sync_task.delay(user_email)
    return {"status": "success", "message": "Delta sync has been triggered.", "task_id": task.id}


@app.get("/settings/rules", tags=["Settings"])
def get_rules(
    current_user: User = Depends(get_current_user_dependency), 
    db: Session = Depends(get_db)
):
    """Fetches all ingestion rules for the current user."""
    user_email = current_user.email
    rules = db.query(IngestionRule).filter(IngestionRule.user_email == user_email).all()
    return {"rules": rules}

@app.post("/settings/rules", tags=["Settings"])
def create_rule(
    rule: Rule,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Creates a new ingestion rule for the current user."""
    user_email = current_user.email
    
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
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Deletes an ingestion rule for the current user."""
    user_email = current_user.email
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
async def progress_stream(current_user: User = Depends(get_current_user_dependency)):
    """
    Streams ingestion progress updates to the client using SSE.
    """
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")

    async def event_generator():
        try:
            pubsub = redis_client.pubsub()
            # Subscribe to the user-specific progress channel
            await pubsub.subscribe(f"progress:{user_email}")
            try:
                while True:
                    # Wait for a message from the channel
                    message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=10)
                    if message and message['data']:
                        try:
                            # Validate that message data is valid JSON
                            import json
                            if isinstance(message['data'], str):
                                json.loads(message['data'])  # Validate JSON format
                                yield {"data": message['data']}
                            elif isinstance(message['data'], bytes):
                                decoded_data = message['data'].decode('utf-8')
                                json.loads(decoded_data)  # Validate JSON format
                                yield {"data": decoded_data}
                            else:
                                print(f"Invalid message format: {type(message['data'])}")
                        except (json.JSONDecodeError, UnicodeDecodeError) as e:
                            print(f"Skipping invalid SSE message: {e}")
                            continue
                    await asyncio.sleep(0.1)
            except asyncio.CancelledError:
                print(f"SSE connection closed for {user_email}")
                await pubsub.unsubscribe(f"progress:{user_email}")
                raise
        except Exception as e:
            # Handle Redis connection errors gracefully
            print(f"Redis connection error for progress stream: {e}")
            # Return a single error event and close the stream
            yield {"event": "error", "data": "Progress updates unavailable"}
            return

    return EventSourceResponse(event_generator())

@app.on_event("startup")
def on_startup():
    """Initialize application on startup."""
    # Create database tables
    create_db_and_tables()
    
    # Initialize production features (commented temporarily for testing)
    # await feature_flags.initialize()
    # await cache_manager.initialize()
    
    # Log startup
    import logging
    logger = logging.getLogger(__name__)
    logger.info("Application started successfully")
    logger.info(f"Environment: {os.getenv('ENVIRONMENT', 'development')}")
    logger.info(f"Database pool size: 50, max overflow: 100")

# @app.on_event("shutdown")
# async def on_shutdown():
#     """Cleanup on application shutdown."""
#     # Cleanup production features
#     await cache_manager.cleanup()
#     
#     # Log shutdown
#     import logging
#     logger = logging.getLogger(__name__)
#     logger.info("Application shutting down gracefully")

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
    # Clear the cookie by setting it to expire immediately
    response.set_cookie(
        key="session_token",
        value="",
        max_age=0,
        expires=0,
        path="/",
        httponly=True,
        secure=False,  # Match the setting used in middleware
        samesite="lax"
    )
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
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
    redirect_response = RedirectResponse(url=frontend_url)
    redirect_response.set_cookie(
        key="session_token", 
        value=session_jwt,
        httponly=True,
        secure=False,
        samesite='lax',
        max_age=60*60*2
    )
    
    return redirect_response

@app.post("/drive/check-updates", tags=["Google Drive"])
def check_drive_updates(current_user: User = Depends(get_current_user_dependency), db: Session = Depends(get_db)):
    """
    Manually triggers delta sync to check for Google Drive updates.
    This endpoint is called when the user opens the Drive Management page.
    """
    print(f"\n=== DRIVE CHECK-UPDATES ENDPOINT CALLED ===")
    user_email = current_user.email
    print(f"User: {user_email}")
    
    # Check if user has Google Drive connected (check BOTH old and new methods)
    user = db.query(User).filter(User.email == user_email).first()
    print(f"User found: {bool(user)}")
    
    # Check new method (Connector table)
    google_drive_connector = db.query(Connector).filter(
        Connector.user_id == current_user.id,
        Connector.service_name == 'google_drive'
    ).first()
    
    has_google_drive = bool(user.encrypted_refresh_token) or (google_drive_connector and google_drive_connector.encrypted_refresh_token)
    print(f"Has Google Drive (old method): {bool(user.encrypted_refresh_token) if user else False}")
    print(f"Has Google Drive (new method): {bool(google_drive_connector and google_drive_connector.encrypted_refresh_token)}")
    
    if has_google_drive:
        print(f"[SUCCESS] MANUALLY TRIGGERING GOOGLE DRIVE DELTA SYNC for {user_email}")
        task = delta_drive_sync_task.delay(user_email)
        print(f"Task ID: {task.id}")
        
        # Also try to renew webhook
        try:
            watch_google_drive(user_email)
            print(f"[SUCCESS] Webhook renewed successfully")
        except Exception as e:
            print(f"[WARNING] Failed to setup webhook: {e}")
        
        print(f"=== END DRIVE CHECK-UPDATES ===")
        return {"status": "checking", "message": "Checking for Google Drive updates..."}
    
    print(f"[WARNING] No Google Drive connected for {user_email}")
    print(f"  Old method token: {bool(user.encrypted_refresh_token) if user else False}")
    print(f"  New method connector: {bool(google_drive_connector)}")
    print(f"=== END DRIVE CHECK-UPDATES ===")
    return {"status": "not_connected", "message": "Google Drive not connected"}

@app.post("/onedrive/check-updates", tags=["OneDrive"])
def check_onedrive_updates(current_user: User = Depends(get_current_user_dependency), db: Session = Depends(get_db)):
    """
    Manually triggers delta sync to check for OneDrive updates.
    This endpoint is called when the user opens the OneDrive Management page.
    """
    print(f"\n=== ONEDRIVE CHECK-UPDATES ENDPOINT CALLED ===")
    user_id = current_user.id
    print(f"User ID: {user_id}, Email: {current_user.email}")
    
    # Check if user has OneDrive connected
    connector = db.query(Connector).filter(
        Connector.user_id == user_id,
        Connector.service_name == "onedrive"
    ).first()
    
    print(f"OneDrive connector found: {bool(connector)}")
    if connector:
        print(f"Has OneDrive access token: {bool(connector.encrypted_access_token)}")
    
    if connector and connector.encrypted_access_token:
        print(f"[SUCCESS] MANUALLY TRIGGERING ONEDRIVE DELTA SYNC for user {user_id}")
        task = delta_onedrive_sync_task.delay(user_id)
        print(f"Task ID: {task.id}")
        print(f"=== END ONEDRIVE CHECK-UPDATES ===")
        return {"status": "checking", "message": "Checking for OneDrive updates..."}
    
    print(f"[WARNING] No OneDrive connected for user {user_id}")
    print(f"=== END ONEDRIVE CHECK-UPDATES ===")
    return {"status": "not_connected", "message": "OneDrive not connected"}

@app.post("/onedrive/trigger-sync", tags=["OneDrive"])
def trigger_onedrive_sync(
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """
    Manually triggers a delta sync for OneDrive.
    """
    user_id = current_user.id
    
    # Check if user has OneDrive connected
    connector = db.query(Connector).filter(
        Connector.user_id == user_id,
        Connector.service_name == "onedrive"
    ).first()
    
    if not connector or not connector.encrypted_access_token:
        raise HTTPException(status_code=400, detail="OneDrive not connected")
    
    print(f"--- Manually triggering OneDrive delta sync for user: {user_id} ---")
    task = delta_onedrive_sync_task.delay(user_id)
    return {"status": "success", "message": "OneDrive delta sync has been triggered.", "task_id": task.id}

@app.post("/onedrive/sync", tags=["OneDrive"])
def sync_onedrive_files(
    request: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """
    Sync specific files from OneDrive.
    """
    file_ids = request.get('file_ids', [])
    
    if not file_ids:
        raise HTTPException(status_code=400, detail="No file IDs provided")
    
    user_id = current_user.id
    
    # Check if user has OneDrive connected
    connector = db.query(Connector).filter(
        Connector.user_id == user_id,
        Connector.service_name == "onedrive"
    ).first()
    
    if not connector or not connector.encrypted_access_token:
        raise HTTPException(status_code=400, detail="OneDrive not connected")
    
    # Import here to avoid circular dependency
    from celery_worker import ingest_single_onedrive_file_task
    
    # Queue tasks for each file
    tasks = []
    for file_id in file_ids:
        task = ingest_single_onedrive_file_task.delay(user_id, file_id)
        tasks.append(task.id)
    
    return {
        "status": "success", 
        "message": f"Started syncing {len(file_ids)} file(s) from OneDrive",
        "task_ids": tasks
    }

@app.post("/onedrive/files/{file_id}/ingest", tags=["OneDrive"])
def ingest_onedrive_file(
    file_id: str,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Triggers the ingestion of a single OneDrive file."""
    user_id = current_user.id
    
    # Check if user has OneDrive connected
    connector = db.query(Connector).filter(
        Connector.user_id == user_id,
        Connector.service_name == "onedrive"
    ).first()
    
    if not connector or not connector.encrypted_access_token:
        raise HTTPException(status_code=400, detail="OneDrive not connected")
    
    from celery_worker import ingest_single_onedrive_file_task
    task = ingest_single_onedrive_file_task.delay(user_id, file_id)
    return {"status": "acknowledged", "message": "File ingestion has started.", "task_id": task.id}

@app.get("/onedrive/full-tree", tags=["OneDrive"])
def list_full_onedrive_tree(
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get the full OneDrive file tree."""
    from onedrive_services import OneDriveService
    
    try:
        # Get OneDrive files
        files = OneDriveService.list_drive_files(db, current_user.id)
        
        # Build tree structure
        def build_tree(items):
            tree = []
            for item in items:
                node = {
                    'id': item.get('id'),
                    'name': item.get('name'),
                    'mimeType': OneDriveService._get_mime_type(item),
                    'children': []
                }
                if 'folder' in item:
                    # For folders, we'd need to recursively fetch children
                    # For now, we'll leave children empty
                    pass
                tree.append(node)
            return tree
        
        return {"tree": build_tree(files)}
    except HTTPException as he:
        # Check if it's an authentication error (401)
        if he.status_code == 401 or "InvalidAuthenticationToken" in str(he.detail) or "JWT is not well formed" in str(he.detail):
            print(f"OneDrive authentication failed for user {current_user.email}: {he.detail}")
            
            # Disable the OneDrive connector
            connector = db.query(Connector).filter(
                Connector.user_id == current_user.id,
                Connector.service_name == "onedrive"
            ).first()
            
            if connector:
                # Delete the connector to force re-authentication
                db.delete(connector)
                db.commit()
                print(f"Deleted OneDrive connector for user {current_user.email} due to authentication failure")
            
            # Return error with authentication failure flag
            return {
                "tree": [],
                "error": "authentication_failed",
                "message": "OneDrive authentication expired. Please reconnect OneDrive from your profile.",
                "requiresReconnect": True
            }
        else:
            # Re-raise other HTTP exceptions
            raise he
    except Exception as e:
        print(f"Error getting OneDrive tree: {e}")
        
        # Check if error message contains JWT or authentication issues
        error_str = str(e)
        if "401" in error_str or "InvalidAuthenticationToken" in error_str or "JWT" in error_str:
            # Disable the OneDrive connector
            connector = db.query(Connector).filter(
                Connector.user_id == current_user.id,
                Connector.service_name == "onedrive"
            ).first()
            
            if connector:
                # Delete the connector to force re-authentication
                db.delete(connector)
                db.commit()
                print(f"Deleted OneDrive connector for user {current_user.email} due to authentication failure")
            
            return {
                "tree": [],
                "error": "authentication_failed",
                "message": "OneDrive authentication expired. Please reconnect OneDrive from your profile.",
                "requiresReconnect": True
            }
        
        return {"tree": []}

@app.get("/onedrive/synced-selection", tags=["OneDrive"])
def get_onedrive_synced_selection(
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get the list of synced OneDrive file IDs."""
    synced_files = db.query(SyncedFile.file_id).filter(
        SyncedFile.user_email == current_user.email,
        SyncedFile.source_type == 'onedrive'
    ).all()
    synced_file_ids = [item[0] for item in synced_files]
    return {"synced_file_ids": synced_file_ids}

@app.post("/onedrive/update-selection", tags=["OneDrive"])
def update_onedrive_selection(
    request: UpdateSelectionRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Update the selection of synced OneDrive files."""
    user_email = current_user.email
    user_id = current_user.id
    
    # Check if user has OneDrive connected
    connector = db.query(Connector).filter(
        Connector.user_id == user_id,
        Connector.service_name == "onedrive"
    ).first()
    
    if not connector or not connector.encrypted_access_token:
        raise HTTPException(status_code=400, detail="OneDrive not connected")
    
    # Perform the calculation synchronously to get an immediate task count
    current_synced_files = db.query(SyncedFile).filter(
        SyncedFile.user_email == user_email,
        SyncedFile.source_type == 'onedrive'
    ).all()
    current_synced_ids = {file.file_id for file in current_synced_files}
    new_selection_ids = set(request.selected_ids)

    ids_to_add = new_selection_ids - current_synced_ids
    ids_to_remove = current_synced_ids - new_selection_ids
    total_tasks = len(ids_to_add) + len(ids_to_remove)

    # Dispatch the background task
    if total_tasks > 0:
        print(f"Dispatching OneDrive sync_selection for {user_email} with {total_tasks} tasks")
        # Import the task here to avoid circular imports
        from celery_worker import onedrive_sync_selection_task
        task = onedrive_sync_selection_task.delay(
            user_id,
            request.selected_ids,
            request.selected_names
        )
        return {"status": "success", "total_tasks": total_tasks, "task_id": task.id}
    
    return {"status": "success", "total_tasks": 0}

@app.get("/onedrive/pending-updates-count", tags=["OneDrive"])
def get_onedrive_pending_updates_count(
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get count of pending OneDrive updates."""
    count = db.query(PendingUpdate).filter(
        PendingUpdate.user_email == current_user.email,
        PendingUpdate.source_type == 'onedrive'
    ).count()
    return {"count": count}

@app.get("/onedrive/pending-updates", tags=["OneDrive"])
def get_onedrive_pending_updates(
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get pending OneDrive file updates."""
    updates = db.query(PendingUpdate).filter(
        PendingUpdate.user_email == current_user.email,
        PendingUpdate.source_type == 'onedrive'
    ).all()
    return {"updates": updates}

@app.post("/onedrive/apply-updates", tags=["OneDrive"])
def apply_onedrive_updates(
    request: UpdateRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Apply selected OneDrive updates."""
    user_email = current_user.email
    user_id = current_user.id
    
    updates_to_process = db.query(PendingUpdate).filter(
        PendingUpdate.user_email == user_email,
        PendingUpdate.source_type == 'onedrive',
        PendingUpdate.id.in_(request.update_ids)
    ).count()

    if updates_to_process > 0:
        from celery_worker import apply_onedrive_updates_task
        task = apply_onedrive_updates_task.delay(user_id, request.update_ids)
        return {"status": "success", "total_tasks": updates_to_process, "task_id": task.id}
    
    return {"status": "success", "total_tasks": 0}

@app.post("/onedrive/ignore-updates", tags=["OneDrive"])
def ignore_onedrive_updates(
    request: UpdateRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Ignore selected OneDrive updates."""
    user_email = current_user.email
    
    # Delete the specified pending updates from the database
    db.query(PendingUpdate).filter(
        PendingUpdate.user_email == user_email,
        PendingUpdate.source_type == 'onedrive',
        PendingUpdate.id.in_(request.update_ids)
    ).delete(synchronize_session=False)
    
    db.commit()
    return {"status": "success", "message": "Selected updates have been ignored."}

@app.get("/drive/files", tags=["Google Drive"])
def get_drive_files(google_creds: dict = Depends(get_google_drive_credentials)):
    """
    Lists files from the authenticated user's Google Drive.
    """
    user_email = google_creds.get("email")
    files = list_drive_files(user_email=user_email)
    return files

# @app.get("/drive/synced-files", tags=["Google Drive"])
# def get_synced_drive_files(current_user: dict = Depends(get_google_drive_credentials)):
#     """
#     Gets a list of all Google Drive files that have been synced for the
#     currently logged-in user.
#     """
#     user_email = current_user.email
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
def get_synced_drive_tree(folder_id: str, current_user: dict = Depends(get_google_drive_credentials), db: Session = Depends(get_db)):
    user_email = current_user['email']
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
# def get_drive_tree(folder_id: str, current_user: dict = Depends(get_google_drive_credentials)):
#     user_email = current_user.email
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
def ingest_drive_file(google_file_id: str, current_user: dict = Depends(get_google_drive_credentials)):
    """Triggers the ingestion of a single Google Drive file."""
    user_email = current_user['email']
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Default progress weights for single file ingestion
    task = ingest_single_drive_file_task.delay(
        user_email, 
        google_file_id,
        start_weight=0,  # Starting at 0%
        task_weight=100,  # This task represents 100% of the work
        total_weight=100,  # Total is 100%
        task_index=1,  # First and only task
        total_tasks=1  # Only one task
    )
    return {"status": "acknowledged", "message": "File ingestion has started.", "task_id": task.id}

@app.delete("/drive/files/{google_file_id}", tags=["Google Drive"])
def desync_drive_file(google_file_id: str, current_user: dict = Depends(get_google_drive_credentials), db: Session = Depends(get_db)):
    """De-syncs (deletes) a single Google Drive file from our system."""
    user_email = current_user['email']
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
        
    try:
        # Get the file name from SyncedFile table first
        synced_file = db.query(SyncedFile).filter(
            SyncedFile.user_email == user_email,
            SyncedFile.file_id == google_file_id,
            SyncedFile.source_type == "google_drive"
        ).first()
        
        if synced_file:
            file_name = synced_file.file_name
            # Use the simpler delete_file_from_all_systems function
            from ingest import delete_file_from_all_systems
            delete_file_from_all_systems(user_email, file_name, google_file_id)
            publish_progress(user_email, 100, f"'{file_name}' removed from synced files.", is_done=True, event="refresh_ui")
        else:
            # If not in SyncedFile, still try to delete from vector DB in case it exists there
            delete_drive_file_by_id(google_file_id, user_email, 0, 1, 1, 0, 1)
        
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete file: {e}")



@app.get("/users/me", tags=["Users"])
def get_current_user(request: Request, db: Session = Depends(get_db)):
    """
    Checks the session cookie and returns the current user's data,
    including their initial sync status.
    Also triggers delta sync if user has been away.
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
def get_sources(current_user = Depends(get_current_user_optional)):
    if not current_user:
        return {"sources": []}

    user_email = current_user.email
    
    # Get all files for the user, then filter in Python
    user_files_filter = rest.Filter(
        must=[
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))
        ],
        must_not=[
            rest.FieldCondition(key="metadata.source_type", match=rest.MatchValue(value="email"))
        ]
    )

    try:
        # Get all user files
        text_points, _ = qdrant_client_instance.scroll(
            collection_name=TEXT_COLLECTION_NAME, 
            scroll_filter=user_files_filter,
            limit=10000, 
            with_payload=True
        )
        media_points, _ = qdrant_client_instance.scroll(
            collection_name=MEDIA_COLLECTION_NAME, 
            scroll_filter=user_files_filter,
            limit=10000, 
            with_payload=True
        )

        # Filter to only manual uploads using source_type or checking all IDs
        text_files = set()
        for p in text_points:
            metadata = p.payload['metadata']
            file_name = metadata['file_name']
            source_type = metadata.get('source_type')
            
            # Use source_type if available
            if source_type:
                if source_type == 'manual_uploads':
                    text_files.add(file_name)
            else:
                # Fallback: check all possible source IDs
                google_file_id = metadata.get('google_file_id')
                onedrive_file_id = metadata.get('onedrive_file_id')
                parent_email_id = metadata.get('parent_email_id')
                
                # Only include if ALL source IDs are None or empty
                if not google_file_id and not onedrive_file_id and not parent_email_id:
                    text_files.add(file_name)
        
        media_files = set()
        for p in media_points:
            metadata = p.payload['metadata']
            file_name = metadata['file_name']
            source_type = metadata.get('source_type')
            
            # Use source_type if available
            if source_type:
                if source_type == 'manual_uploads':
                    media_files.add(file_name)
            else:
                # Fallback: check all possible source IDs
                google_file_id = metadata.get('google_file_id')
                onedrive_file_id = metadata.get('onedrive_file_id')
                parent_email_id = metadata.get('parent_email_id')
                
                # Only include if ALL source IDs are None or empty
                if not google_file_id and not onedrive_file_id and not parent_email_id:
                    media_files.add(file_name)
        
        unique_filenames = text_files.union(media_files)
        return {"sources": sorted(list(unique_filenames))}
        
    except Exception as e:
        print(f"ERROR in /sources endpoint for user {user_email}: {e}")
        return {"sources": []}

@app.post("/ingest_url", summary="Ingest content from a URL")
def ingest_from_url(
    request: UrlRequest,
    current_user: User = Depends(get_current_user_dependency)
):
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

    # Pass the user's email to the Celery task
    task = ingest_url_task.delay(request.url, user_email)
    
    return {"status": "success", "url": request.url, "task_id": task.id}

@app.post("/upload")
def upload_document(
    file: UploadFile = File(...),
    # Use our dependency to get the logged-in user's identity
    current_user: User = Depends(get_current_user_dependency)
):
    user_email = current_user.email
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
    current_user: User = Depends(get_current_user_dependency), # Use the strict dependency
    db: Session = Depends(get_db)
):
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    filename_to_delete = request.filename
    
    try:
        # First, check if this file has a google_file_id (Drive or OneDrive file)
        # by querying the vector database to get the metadata
        google_file_id = None
        
        # Try to find the file in text collection first
        user_file_filter = rest.Filter(must=[
            rest.FieldCondition(key="metadata.file_name", match=rest.MatchValue(value=filename_to_delete)),
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))
        ])
        
        # Get one point to check metadata
        points, _ = qdrant_client_instance.scroll(
            collection_name=TEXT_COLLECTION_NAME,
            scroll_filter=user_file_filter,
            limit=1,
            with_payload=True
        )
        
        if not points:
            # Try media collection
            points, _ = qdrant_client_instance.scroll(
                collection_name=MEDIA_COLLECTION_NAME,
                scroll_filter=user_file_filter,
                limit=1,
                with_payload=True
            )
        
        if points and len(points) > 0:
            metadata = points[0].payload.get('metadata', {})
            google_file_id = metadata.get('google_file_id')
            if google_file_id:
                print(f"File {filename_to_delete} has google_file_id: {google_file_id}, will remove from SyncedFile")
        
        # 1. User-specific deletion from Qdrant
        for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
            qdrant_client_instance.delete(
                collection_name=coll_name,
                points_selector=rest.FilterSelector(filter=user_file_filter)
            )

        # 2. User-specific deletion from MinIO - try all possible paths
        # Determine likely source type based on metadata
        source_type = None
        if google_file_id:
            # Check if it's Google Drive or OneDrive
            synced_file = db.query(SyncedFile).filter(
                SyncedFile.file_id == google_file_id
            ).first()
            if synced_file:
                source_type = synced_file.source_type
        
        # Build list of paths to try
        possible_paths = []
        if source_type == "google_drive":
            possible_paths.append(f"{user_email}/google_drive/{filename_to_delete}")
        elif source_type == "onedrive":
            possible_paths.append(f"{user_email}/onedrive/{filename_to_delete}")
        else:
            # Try all possible paths
            possible_paths = [
                f"{user_email}/google_drive/{filename_to_delete}",
                f"{user_email}/onedrive/{filename_to_delete}",
                f"{user_email}/gmail/{filename_to_delete}",
                f"{user_email}/manual_uploads/{filename_to_delete}",
            ]
        # Always try legacy path as fallback
        possible_paths.append(f"{user_email}/{filename_to_delete}")
        
        for minio_path in possible_paths:
            try:
                minio_client.remove_object("documents", minio_path)
                print(f"Deleted from MinIO: {minio_path}")
                break  # Stop after successful deletion
            except Exception as minio_error:
                continue  # Try next path
        
        # 3. If this was a Drive/OneDrive file, remove from SyncedFile table
        if google_file_id:
            deleted_count = db.query(SyncedFile).filter(
                SyncedFile.user_email == user_email,
                SyncedFile.file_id == google_file_id
            ).delete(synchronize_session=False)
            db.commit()
            print(f"Removed {deleted_count} entries from SyncedFile table for file_id: {google_file_id}")
        
        print(f"--- Successfully deleted '{filename_to_delete}' for user {user_email} ---")

    except Exception as e:
        print(f"Error during delete for user {user_email}: {e}")
        raise HTTPException(status_code=500, detail="Error during file deletion.")
    publish_progress(user_email, 100, f"'{filename_to_delete}' deleted successfully.", is_done=True, event="refresh_ui")
    return {"status": "success", "deleted_filename": filename_to_delete}

@app.get("/tags", tags=["Metadata"])
def get_user_tags(current_user: User = Depends(get_current_user_dependency)):
    """
    Retrieves a unique, aggregated list of all 'KeyTopics' and 'ProjectNames'
    extracted from the user's ingested documents.
    """
    user_email = current_user.email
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
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not validate credentials")

    # Check for file search intent
    is_file_search = any(keyword in request.question.lower() for keyword in [
        "find", "search", "look for", "locate", "where", "which file", "what file",
        "document about", "file about", "show me"
    ])
    
    if request.active_files:
        # --- PATH 1: FOCUS MODE ---
        # If the user has files in their focus tray, use focused RAG
        response_data = answer_from_focused_files(
            question=request.question,
            chat_history=request.chat_history,
            focus_files=request.active_files,
            user_email=user_email,
            focus_session_id=request.session_id
        )
    elif is_file_search:
        # --- PATH 2: FILE SEARCH MODE ---
        # User is explicitly searching for files
        search_results = llm_powered_file_search(
            query=request.question,
            user_email=user_email,
            chat_history=request.chat_history,
            limit=5  # Return more files for better coverage
        )
        
        # Format response for file search
        if search_results.get("status") == "success" and search_results.get("files"):
            files_text = "\n\n".join([
                f"[FILE] **{file['file_name']}** (Relevance: {file['relevance_score']*100:.1f}%)\n"
                f"   {file['description']}"
                for file in search_results["files"]
            ])
            response_data = {
                "answer": f"I found {len(search_results['files'])} relevant files:\n\n{files_text}",
                "citations": search_results["files"],
                "search_mode": True
            }
        else:
            response_data = {
                "answer": search_results.get("message", "No files found matching your description."),
                "citations": [],
                "search_mode": True
            }
    else:
        # --- PATH 3: GENERAL Q&A MODE ---
        # General question answering across entire knowledge base
        response_data = answer_general_knowledge_base(
            question=request.question,
            chat_history=request.chat_history,
            user_email=user_email,
            session_id=request.session_id
        )
    
    # Store citations in database if session_id is provided
    if request.session_id:
        try:
            # Verify session belongs to user
            session = db.query(ChatSession).filter(
                ChatSession.id == request.session_id,
                ChatSession.user_email == user_email
            ).first()
            
            if session:
                # Get the last assistant message for this session to attach citations
                last_message = db.query(ChatMessage).filter(
                    ChatMessage.session_id == request.session_id,
                    ChatMessage.sender == "assistant"
                ).order_by(ChatMessage.id.desc()).first()
                
                if last_message:
                    # Delete existing citations for this message
                    db.query(ChatCitation).filter(ChatCitation.message_id == last_message.id).delete()
                    
                    # Add new citations based on response type
                    citations_to_save = []
                    
                    if response_data.get("citations"):
                        # New format with citations array
                        citations_to_save = response_data["citations"]
                    elif response_data.get("results"):
                        # Legacy format with results array
                        for result in response_data["results"]:
                            metadata = result.get("metadata", {})
                            citations_to_save.append({
                                "file_name": metadata.get("file_name", "Unknown"),
                                "file_id": metadata.get("file_id"),
                                "source_url": metadata.get("source"),
                                "chunk_content": result.get("page_content", "")[:1000]
                            })
                    
                    # Save citations to database
                    for idx, citation_data in enumerate(citations_to_save, 1):
                        # Handle both file search and Q&A citation formats
                        if response_data.get("search_mode"):
                            # File search mode - citations are file descriptions
                            citation = ChatCitation(
                                message_id=last_message.id,
                                file_name=citation_data.get("file_name", "Unknown"),
                                file_id=citation_data.get("file_id"),
                                chunk_content=citation_data.get("description", ""),
                                source_url=None
                            )
                        else:
                            # Q&A mode - citations are text chunks
                            citation = ChatCitation(
                                message_id=last_message.id,
                                file_name=citation_data.get("file_name", "Unknown"),
                                file_id=citation_data.get("file_id"),
                                source_url=citation_data.get("source_url"),
                                chunk_content=citation_data.get("chunk_content", ""),
                                highlight_start=citation_data.get("highlight_start"),
                                highlight_end=citation_data.get("highlight_end")
                            )
                        db.add(citation)
                    
                    db.commit()
        except Exception as e:
            print(f"Failed to save citations: {e}")
            # Don't fail the request if citation saving fails
    
    return response_data



@app.get("/emails/list/{category}", tags=["Gmail"])
def get_email_list(category: str, page_token: str = None, current_user: dict = Depends(get_gmail_credentials)):
    """
    Fetches a list of email headers for a given category (e.g., INBOX, SPAM).
    """
    user_email = current_user['email']
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    return list_emails(user_email=user_email, category=category.upper(), page_token=page_token)

@app.post("/emails/{message_id}/ingest", tags=["Gmail"])
def schedule_email_ingest(message_id: str, current_user: dict = Depends(get_gmail_credentials)):
    """
    Schedules a background task to ingest a single email and its attachments.
    """
    user_email = current_user['email']
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

    # This calls the Celery task that we will create in the next step.
    task = ingest_email_task.delay(user_email, message_id)
    return {"status": "success", "message": "Email ingestion has been scheduled.", "task_id": task.id}


@app.post("/emails/status", tags=["Gmail"])
def get_email_statuses(request: EmailStatusRequest, current_user: dict = Depends(get_gmail_credentials)):
    """
    Checks which of the given email IDs are already synced for the user.
    """
    user_email = current_user['email']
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
def desync_email(message_id: str, current_user: dict = Depends(get_gmail_credentials)):
    """
    De-syncs an email and its attachments from the system.
    """
    user_email = current_user['email']
    return delete_email_by_id(user_email, message_id)

@app.post("/emails/sync-all", tags=["Gmail"])
def schedule_sync_all(request: SyncAllRequest, current_user: dict = Depends(get_gmail_credentials)):
    user_email = current_user['email']
    task = bulk_ingest_emails_task.delay(user_email, request.category)
    return {"status": "success", "message": "Bulk email sync has been scheduled.", "task_id": task.id}

@app.post("/emails/desync-all", tags=["Gmail"])
def schedule_desync_all(current_user: dict = Depends(get_gmail_credentials)):
    user_email = current_user['email']
    task = bulk_desync_emails_task.delay(user_email)
    return {"status": "success", "message": "Bulk email de-sync has been scheduled.", "task_id": task.id}

@app.get("/drive/full-tree", tags=["Drive Management"])
def list_full_drive_tree(current_user: dict = Depends(get_google_drive_credentials)):
     user_email = current_user['email']
     return get_full_drive_tree(user_email=user_email)

@app.get("/drive/synced-selection", tags=["Drive Management"])
def get_synced_selection(current_user: dict = Depends(get_google_drive_credentials), db: Session = Depends(get_db)):
    user_email = current_user['email']
    synced_files = db.query(SyncedFile.file_id).filter(SyncedFile.user_email == user_email).all()
    synced_file_ids = [item[0] for item in synced_files]
    return {"synced_file_ids": synced_file_ids}

@app.post("/drive/update-selection", tags=["Drive Management"])
def update_synced_selection(
    request: UpdateSelectionRequest, 
    current_user: dict = Depends(get_google_drive_credentials),
    db: Session = Depends(get_db) # Add DB session dependency
):
    user_email = current_user['email']
    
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
def get_pending_updates_count(current_user: User = Depends(get_current_user_dependency), db: Session = Depends(get_db)):
    user_email = current_user.email
    count = db.query(PendingUpdate).filter(
        PendingUpdate.user_email == user_email,
        PendingUpdate.source_type == 'google_drive'
    ).count()
    return {"count": count}

@app.get("/drive/pending-updates", tags=["Drive Management"])
def get_pending_updates(current_user: User = Depends(get_current_user_dependency), db: Session = Depends(get_db)):
    user_email = current_user.email
    updates = db.query(PendingUpdate).filter(
        PendingUpdate.user_email == user_email,
        PendingUpdate.source_type == 'google_drive'
    ).all()
    return {"updates": updates}

@app.post("/drive/apply-updates", tags=["Drive Management"])
def apply_pending_updates(request: UpdateRequest, current_user: User = Depends(get_current_user_dependency), db: Session = Depends(get_db)):
    user_email = current_user.email
    updates_to_process = db.query(PendingUpdate).filter(
       PendingUpdate.user_email == user_email,
       PendingUpdate.id.in_(request.update_ids)
    ).count()

    if updates_to_process > 0:
       apply_updates_task.delay(user_email, request.update_ids)
    return {"status": "success", "total_tasks": updates_to_process}

@app.post("/drive/ignore-updates", tags=["Drive Management"])
def ignore_pending_updates(request: UpdateRequest, current_user: User = Depends(get_current_user_dependency), db: Session = Depends(get_db)):
    user_email = current_user.email
    
    # Delete the specified pending updates from the database
    db.query(PendingUpdate).filter(
        PendingUpdate.user_email == user_email,
        PendingUpdate.id.in_(request.update_ids)
    ).delete(synchronize_session=False)
    
    db.commit()
    return {"status": "success", "message": "Selected updates have been ignored."}

# Chat History Endpoints

@app.get("/chats", tags=["Chat History"], response_model=Dict)
def list_chat_sessions(
    page: int = 1,
    limit: int = 20,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """List user's chat sessions with pagination."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Calculate offset for pagination
    offset = (page - 1) * limit
    
    # Get total count for pagination metadata
    total_count = db.query(ChatSession).filter(ChatSession.user_email == user_email).count()
    
    # Get paginated sessions ordered by most recent first
    sessions = db.query(ChatSession).filter(
        ChatSession.user_email == user_email
    ).order_by(ChatSession.updated_at.desc()).offset(offset).limit(limit).all()
    
    # Convert to response models
    session_responses = []
    for session in sessions:
        session_dict = {
            "id": session.id,
            "title": session.title,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "mode": session.mode if hasattr(session, 'mode') else 'general',
            "focus_sessions": []
        }
        
        # Add focus sessions if in research mode
        if hasattr(session, 'focus_sessions') and session.focus_sessions:
            session_dict["focus_sessions"] = [
                {
                    "id": fs.id,
                    "name": fs.name,
                    "state": fs.state,
                    "focus_files": fs.focus_files,
                    "created_at": fs.created_at
                }
                for fs in session.focus_sessions
            ]
        
        session_responses.append(session_dict)
    
    return {
        "sessions": session_responses,
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total_count,
            "pages": (total_count + limit - 1) // limit
        }
    }

@app.post("/chats", tags=["Chat History"], response_model=ChatSessionResponse)
def create_chat_session(
    request: CreateChatSessionRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Create a new chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Create new chat session
    new_session = ChatSession(
        user_email=user_email,
        title=request.title,
        mode=request.mode
    )
    
    db.add(new_session)
    db.commit()
    db.refresh(new_session)
    
    return ChatSessionResponse.from_orm(new_session)

@app.get("/chats/{session_id}", tags=["Chat History"], response_model=ChatSessionWithMessagesResponse)
def get_chat_session(
    session_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get a specific chat session with all messages and citations."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Get session with user isolation
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    return ChatSessionWithMessagesResponse.from_orm(session)

@app.put("/chats/{session_id}", tags=["Chat History"], response_model=ChatSessionResponse)
def update_chat_session(
    session_id: int,
    request: UpdateChatSessionRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Update chat session (title, focus_files)."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Get session with user isolation
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Update fields if provided
    if request.title is not None:
        session.title = request.title
    if request.focus_files is not None:
        session.focus_files = request.focus_files
        session.is_focus_mode = bool(request.focus_files)
    
    db.commit()
    db.refresh(session)
    
    return ChatSessionResponse.from_orm(session)

@app.delete("/chats/{session_id}", tags=["Chat History"])
def delete_chat_session(
    session_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Delete a chat session and all its messages."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Get session with user isolation
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Delete session (cascade will handle messages and citations)
    db.delete(session)
    db.commit()
    
    return {"status": "success", "message": "Chat session deleted"}

@app.post("/chats/{session_id}/messages", tags=["Chat History"], response_model=ChatMessageResponse)
def add_message_to_chat(
    session_id: int,
    request: CreateChatMessageRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Add a message to a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Verify session exists and belongs to user
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Create new message
    new_message = ChatMessage(
        session_id=session_id,
        content=request.content,
        sender=request.sender,
        message_type=request.message_type
    )
    
    db.add(new_message)
    db.commit()
    db.refresh(new_message)
    
    # Add citations if provided
    if request.citations:
        for citation_data in request.citations:
            citation = ChatCitation(
                message_id=new_message.id,
                file_name=citation_data.get("file_name", ""),
                source_url=citation_data.get("source_url"),
                chunk_content=citation_data.get("chunk_content")
            )
            db.add(citation)
        
        db.commit()
        db.refresh(new_message)
    
    # Update session's updated_at timestamp
    session.updated_at = func.now()
    db.commit()
    
    return ChatMessageResponse.from_orm(new_message)

# Citation endpoints for messages
@app.post("/chats/{chat_id}/messages/{message_id}/citations", tags=["Chat History"])
def save_message_citations(
    chat_id: int,
    message_id: int,
    citations_data: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Save citations for a specific message."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Verify the chat belongs to the user
    session = db.query(ChatSession).filter(
        ChatSession.id == chat_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Verify the message exists and belongs to this chat
    message = db.query(ChatMessage).filter(
        ChatMessage.id == message_id,
        ChatMessage.session_id == chat_id
    ).first()
    
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    # Delete existing citations for this message
    db.query(ChatCitation).filter(ChatCitation.message_id == message_id).delete()
    
    # Add new citations
    citations = citations_data.get("citations", [])
    for citation_data in citations:
        citation = ChatCitation(
            message_id=message_id,
            file_name=citation_data.get("file_name", ""),
            source_url=citation_data.get("source_url"),
            chunk_content=citation_data.get("chunk_content"),
            file_id=citation_data.get("file_id")
        )
        db.add(citation)
    
    db.commit()
    
    return {"status": "success", "message": f"Saved {len(citations)} citations"}

@app.get("/chats/{chat_id}/messages/{message_id}/citations", tags=["Chat History"])
def get_message_citations(
    chat_id: int,
    message_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get citations for a specific message."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Verify the chat belongs to the user
    session = db.query(ChatSession).filter(
        ChatSession.id == chat_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Verify the message exists and belongs to this chat
    message = db.query(ChatMessage).filter(
        ChatMessage.id == message_id,
        ChatMessage.session_id == chat_id
    ).first()
    
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    # Get citations
    citations = db.query(ChatCitation).filter(
        ChatCitation.message_id == message_id
    ).all()
    
    return {"citations": [
        {
            "file_name": c.file_name,
            "source_url": c.source_url,
            "chunk_content": c.chunk_content,
            "file_id": c.file_id
        } for c in citations
    ]}

@app.delete("/chats/cleanup", tags=["Chat History"])
def cleanup_old_chats(
    days_old: int = 15,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Remove chat sessions older than specified days (default: 15 days)."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Calculate cutoff date
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_old)
    
    # Find and delete old sessions
    old_sessions = db.query(ChatSession).filter(
        ChatSession.user_email == user_email,
        ChatSession.updated_at < cutoff_date
    ).all()
    
    deleted_count = len(old_sessions)
    
    for session in old_sessions:
        db.delete(session)
    
    db.commit()
    
    return {
        "status": "success", 
        "message": f"Deleted {deleted_count} chat sessions older than {days_old} days"
    }

# Pin/Unpin Chat Endpoints
@app.post("/chats/{session_id}/pin", tags=["Chat Management"])
def pin_chat(
    session_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Pin or unpin a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    session.is_pinned = not session.is_pinned
    session.updated_at = func.now()
    db.commit()
    
    return {"status": "success", "is_pinned": session.is_pinned}

@app.delete("/chats/{session_id}/pin", tags=["Chat Management"])
def unpin_chat(
    session_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Unpin a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    session.is_pinned = False
    session.updated_at = func.now()
    db.commit()
    
    return {"status": "success", "is_pinned": False}

# Tag Management Endpoints
@app.post("/chats/{session_id}/tags", tags=["Chat Management"])
def add_tag(
    session_id: int,
    tag_data: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Add a tag to a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    tag = tag_data.get("tag")
    if not tag or not isinstance(tag, str):
        raise HTTPException(status_code=400, detail="Tag must be a non-empty string")
    
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Initialize tags if None
    if session.tags is None:
        session.tags = []
    
    # Add tag if not already present
    if tag not in session.tags:
        session.tags = session.tags + [tag]
        session.updated_at = func.now()
        db.commit()
    
    return {"status": "success", "tags": session.tags}

@app.delete("/chats/{session_id}/tags/{tag}", tags=["Chat Management"])
def remove_tag(
    session_id: int,
    tag: str,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Remove a tag from a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    if session.tags and tag in session.tags:
        session.tags = [t for t in session.tags if t != tag]
        session.updated_at = func.now()
        db.commit()
    
    return {"status": "success", "tags": session.tags or []}

# Chat Sharing Endpoints
@app.post("/chats/share", tags=["Chat Sharing"])
def create_shared_chat(
    share_data: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Create a shareable link for a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    chat_id = share_data.get("chat_id")
    expiration = share_data.get("expiration")
    password = share_data.get("password")
    
    if not chat_id:
        raise HTTPException(status_code=400, detail="chat_id is required")
    
    # Verify chat belongs to user
    session = db.query(ChatSession).filter(
        ChatSession.id == chat_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Generate unique share token
    share_token = str(uuid.uuid4())
    
    # Calculate expiration date
    expires_at = None
    if expiration and expiration != 'never':
        if expiration == '1h':
            expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        elif expiration == '24h':
            expires_at = datetime.now(timezone.utc) + timedelta(days=1)
        elif expiration == '7d':
            expires_at = datetime.now(timezone.utc) + timedelta(days=7)
        elif expiration == '30d':
            expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    
    # Hash password if provided
    password_hash = None
    if password:
        import hashlib
        password_hash = hashlib.sha256(password.encode()).hexdigest()
    
    # Create shared chat record
    shared_chat = SharedChat(
        session_id=chat_id,
        share_token=share_token,
        password_hash=password_hash,
        expires_at=expires_at,
        allow_download=share_data.get("allow_download", False),
        include_files=share_data.get("include_files", True),
        include_images=share_data.get("include_images", True)
    )
    
    db.add(shared_chat)
    db.commit()
    
    return {
        "status": "success",
        "share_token": share_token,
        "expires_at": expires_at.isoformat() if expires_at else None
    }

# Focus Mode Template Endpoints
@app.get("/focus-templates", tags=["Focus Mode"])
def get_focus_templates(
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get all focus mode templates for the current user."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    templates = db.query(FocusTemplate).filter(
        FocusTemplate.user_email == user_email
    ).order_by(FocusTemplate.updated_at.desc()).all()
    
    return {"templates": [
        {
            "id": t.id,
            "name": t.name,
            "description": t.description,
            "files": t.files,
            "created_at": t.created_at.isoformat(),
            "updated_at": t.updated_at.isoformat(),
            "usage_count": t.usage_count,
            "last_used": t.last_used.isoformat() if t.last_used else None
        } for t in templates
    ]}

@app.post("/focus-templates", tags=["Focus Mode"])
def create_focus_template(
    template_data: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Create a new focus mode template."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    name = template_data.get("name")
    files = template_data.get("files", [])
    
    if not name:
        raise HTTPException(status_code=400, detail="Template name is required")
    
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required")
    
    template = FocusTemplate(
        user_email=user_email,
        name=name,
        description=template_data.get("description"),
        files=files
    )
    
    db.add(template)
    db.commit()
    db.refresh(template)
    
    return {
        "status": "success",
        "id": template.id,
        "message": f"Template '{name}' created successfully"
    }

@app.delete("/focus-templates/{template_id}", tags=["Focus Mode"])
def delete_focus_template(
    template_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Delete a focus mode template."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    template = db.query(FocusTemplate).filter(
        FocusTemplate.id == template_id,
        FocusTemplate.user_email == user_email
    ).first()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    db.delete(template)
    db.commit()
    
    return {"status": "success", "message": "Template deleted successfully"}

# Focus Mode History and Statistics
@app.get("/focus-history", tags=["Focus Mode"])
def get_focus_history(
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get focus mode history for the current user."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Get recent focus mode sessions
    focus_sessions = db.query(ChatSession).filter(
        ChatSession.user_email == user_email,
        ChatSession.is_focus_mode == True,
        ChatSession.focus_files != None
    ).order_by(ChatSession.updated_at.desc()).limit(20).all()
    
    return {"history": [
        {
            "id": s.id,
            "title": s.title,
            "focus_files": s.focus_files,
            "created_at": s.created_at.isoformat(),
            "updated_at": s.updated_at.isoformat()
        } for s in focus_sessions
    ]}

@app.get("/focus-statistics", tags=["Focus Mode"])
def get_focus_statistics(
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get focus mode usage statistics."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    # Get focus sessions
    focus_sessions = db.query(ChatSession).filter(
        ChatSession.user_email == user_email,
        ChatSession.is_focus_mode == True,
        ChatSession.focus_files != None
    ).all()
    
    total_sessions = len(focus_sessions)
    total_files = 0
    file_usage = {}
    
    for session in focus_sessions:
        if session.focus_files:
            session_file_count = len(session.focus_files)
            total_files += session_file_count
            
            # Count file usage
            for file_id in session.focus_files:
                if file_id not in file_usage:
                    file_usage[file_id] = {"count": 0, "last_used": session.updated_at.isoformat()}
                file_usage[file_id]["count"] += 1
                if session.updated_at.isoformat() > file_usage[file_id]["last_used"]:
                    file_usage[file_id]["last_used"] = session.updated_at.isoformat()
    
    avg_files = total_files / total_sessions if total_sessions > 0 else 0
    
    return {
        "total_focus_sessions": total_sessions,
        "total_files_used": len(file_usage),
        "avg_files_per_session": round(avg_files, 1),
        "file_usage": file_usage
    }

# Chat Export Endpoints
@app.post("/chats/export/markdown", tags=["Chat Export"])
def export_chats_markdown(
    export_data: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Export chat sessions as Markdown."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    chat_ids = export_data.get("chat_ids", [])
    if not chat_ids:
        raise HTTPException(status_code=400, detail="No chat IDs provided")
    
    # Fetch chat sessions with messages and citations eagerly loaded
    from sqlalchemy.orm import joinedload
    sessions = db.query(ChatSession).options(
        joinedload(ChatSession.messages).joinedload(ChatMessage.citations)
    ).filter(
        ChatSession.id.in_(chat_ids),
        ChatSession.user_email == user_email
    ).all()
    
    if not sessions:
        raise HTTPException(status_code=404, detail="No chat sessions found")
    
    # Generate Markdown content
    markdown_content = generate_markdown_export(sessions, export_data)
    
    # Create downloadable response
    response = Response(
        content=markdown_content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={export_data.get('filename', 'chat-export')}.md"}
    )
    return response

@app.post("/chats/export/pdf", tags=["Chat Export"])
def export_chats_pdf(
    export_data: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Export chat sessions as PDF."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    chat_ids = export_data.get("chat_ids", [])
    if not chat_ids:
        raise HTTPException(status_code=400, detail="No chat IDs provided")
    
    # For now, return a simple PDF placeholder
    # In a real implementation, you'd use libraries like reportlab or weasyprint
    return {
        "status": "success", 
        "message": "PDF export feature will be implemented with reportlab library",
        "suggestion": "Use Markdown export for now and convert to PDF using pandoc"
    }

def generate_markdown_export(sessions, export_options):
    """Generate Markdown content for chat export."""
    content = []
    
    # Header
    content.append("# Chat Export")
    content.append(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    content.append(f"Total Sessions: {len(sessions)}")
    content.append("")
    
    for session in sessions:
        # Session header
        content.append(f"## {session.title}")
        
        if export_options.get("include_timestamps", True):
            content.append(f"**Created:** {session.created_at.strftime('%Y-%m-%d %H:%M:%S')}")
            content.append(f"**Updated:** {session.updated_at.strftime('%Y-%m-%d %H:%M:%S')}")
        
        if session.is_focus_mode and export_options.get("include_focus_files", True):
            content.append(f"**Focus Mode:** Yes")
            if session.focus_files:
                content.append("**Focus Files:**")
                for file_id in session.focus_files:
                    content.append(f"- {file_id}")
        
        if session.is_pinned:
            content.append("**Pinned:** Yes")
            
        if session.tags:
            content.append(f"**Tags:** {', '.join(session.tags)}")
        
        content.append("")
        
        # Messages
        if session.messages:
            content.append("### Messages")
            content.append("")
            
            for message in session.messages:
                role = "**User**" if message.sender == "user" else "**Assistant**"
                
                if export_options.get("include_timestamps", True):
                    timestamp = message.timestamp.strftime('%H:%M:%S')
                    content.append(f"{role} ({timestamp}):")
                else:
                    content.append(f"{role}:")
                
                content.append("")
                content.append(message.content)
                content.append("")
                
                # Add citations if available and requested
                if export_options.get("include_citations", True) and hasattr(message, 'citations') and message.citations:
                    content.append("**Sources:**")
                    for citation in message.citations:
                        file_name = getattr(citation, 'file_name', 'Unknown')
                        source_url = getattr(citation, 'source_url', None)
                        if source_url:
                            content.append(f"- [{file_name}]({source_url})")
                        else:
                            content.append(f"- {file_name}")
                    content.append("")
        
        content.append("---")
        content.append("")
    
    # Footer
    content.append("*Generated with Claude Code Chat Export*")
    
    return "\n".join(content)


# ==================== SHARING ENDPOINTS ====================

class CreateShareLinkRequest(BaseModel):
    """Request model for creating a share link"""
    chat_session_id: int
    title: str
    description: Optional[str] = None
    expires_in_hours: Optional[int] = 168  # Default 7 days
    max_views: Optional[int] = None
    allow_comments: bool = False
    require_password: bool = False
    password: Optional[str] = None
    allowed_emails: Optional[List[str]] = None


class AddCommentRequest(BaseModel):
    """Request model for adding a comment to a shared chat"""
    author_name: str
    content: str
    author_email: Optional[str] = None


@app.post("/chats/{session_id}/share", tags=["Chat Sharing"])
def create_share_link(
    session_id: int,
    request: CreateShareLinkRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Create a shareable link for a chat session"""
    
    # Verify chat session exists and belongs to user
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == current_user.email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Get user ID
    user = db.query(User).filter(User.email == current_user.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Create share link
    # Convert hours to days for the service
    expires_in_days = None
    if request.expires_in_hours:
        expires_in_days = request.expires_in_hours / 24
    
    # Hash password if provided
    password_hash = None
    if request.require_password and request.password:
        from security import hash_password
        password_hash = hash_password(request.password)
    
    share_link = ShareLinkService.create_share_link(
        db=db,
        user_id=user.id,
        chat_session_id=session_id,
        title=request.title,
        description=request.description,
        expires_in_days=expires_in_days,
        max_views=request.max_views,
        allow_comments=request.allow_comments,
        require_password=request.require_password,
        password_hash=password_hash,
        allowed_emails=request.allowed_emails
    )
    
    # Build share URL - point to frontend for React app, backend will handle direct access
    base_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
    share_url = f"{base_url}/shared/{share_link.share_token}"
    
    return {
        "id": share_link.id,
        "share_url": share_url,
        "share_token": share_link.share_token,
        "title": share_link.title,
        "expires_at": share_link.expires_at.isoformat() if share_link.expires_at else None,
        "max_views": share_link.max_views,
        "allow_comments": share_link.allow_comments,
        "require_password": share_link.require_password
    }


def generate_shared_chat_html(share_link, session, messages, views_remaining):
    """Generate HTML for displaying shared chat"""
    
    # Convert messages to HTML
    messages_html = ""
    for msg in messages:
        sender_class = "user-message" if msg["sender"] == "user" else "assistant-message"
        
        # Format message content with markdown support
        content = msg["content"].replace("\n", "<br>")
        
        # Add citations if available
        citations_html = ""
        if "citations" in msg and msg["citations"]:
            citations_html = '<div class="citations">'
            for i, citation in enumerate(msg["citations"], 1):
                citations_html += f'''
                <div class="citation">
                    <span class="citation-number">[{i}]</span>
                    <span class="citation-file">{citation.get("file_name", "Unknown")}</span>
                    <div class="citation-content">{citation.get("chunk_content", "")[:200]}...</div>
                </div>
                '''
            citations_html += '</div>'
        
        messages_html += f'''
        <div class="message {sender_class}">
            <div class="message-header">
                <span class="sender">{msg["sender"].title()}</span>
                <span class="timestamp">{msg.get("timestamp", "")}</span>
            </div>
            <div class="message-content">
                {content}
                {citations_html}
            </div>
        </div>
        '''
    
    html = f'''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{share_link.title} - Shared Chat</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
            overflow-y: auto;
        }}
        
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
            overflow: hidden;
            display: flex;
            flex-direction: column;
            max-height: 90vh;
        }}
        
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            text-align: center;
            border-bottom: 1px solid #e5e7eb;
        }}
        
        .header h1 {{
            font-size: 28px;
            margin-bottom: 10px;
            font-weight: 600;
        }}
        
        .header .description {{
            font-size: 16px;
            opacity: 0.9;
            margin-bottom: 15px;
        }}
        
        .metadata {{
            display: flex;
            justify-content: center;
            gap: 30px;
            font-size: 14px;
            opacity: 0.8;
            flex-wrap: wrap;
        }}
        
        .metadata span {{
            display: flex;
            align-items: center;
            gap: 5px;
        }}
        
        .chat-container {{
            flex: 1;
            overflow-y: auto;
            padding: 30px;
            background: #f9fafb;
            min-height: 0;
        }}
        
        .message {{
            margin-bottom: 25px;
            animation: fadeIn 0.3s ease-in;
        }}
        
        @keyframes fadeIn {{
            from {{
                opacity: 0;
                transform: translateY(10px);
            }}
            to {{
                opacity: 1;
                transform: translateY(0);
            }}
        }}
        
        .user-message .message-content {{
            background: #e0f2fe;
            color: #0c4a6e;
            padding: 15px 20px;
            border-radius: 18px 18px 4px 18px;
            margin-left: auto;
            max-width: 70%;
            border: 1px solid #7dd3fc;
        }}
        
        .assistant-message .message-content {{
            background: white;
            color: #1f2937;
            padding: 15px 20px;
            border-radius: 18px 18px 18px 4px;
            max-width: 85%;
            border: 1px solid #e5e7eb;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
        }}
        
        .message-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
            padding: 0 5px;
        }}
        
        .user-message .message-header {{
            flex-direction: row-reverse;
        }}
        
        .sender {{
            font-weight: 600;
            font-size: 14px;
            color: #6b7280;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        
        .timestamp {{
            font-size: 12px;
            color: #9ca3af;
        }}
        
        .citations {{
            margin-top: 15px;
            padding-top: 15px;
            border-top: 1px solid #e5e7eb;
        }}
        
        .citation {{
            background: #f3f4f6;
            padding: 10px;
            border-radius: 8px;
            margin-bottom: 8px;
            border-left: 3px solid #8b5cf6;
        }}
        
        .citation-number {{
            font-weight: 600;
            color: #8b5cf6;
            margin-right: 8px;
        }}
        
        .citation-file {{
            font-weight: 500;
            color: #4b5563;
            font-size: 14px;
        }}
        
        .citation-content {{
            margin-top: 5px;
            font-size: 13px;
            color: #6b7280;
            line-height: 1.5;
        }}
        
        .footer {{
            padding: 20px;
            background: white;
            border-top: 1px solid #e5e7eb;
            text-align: center;
            color: #6b7280;
            font-size: 14px;
        }}
        
        .warning {{
            background: #fef3c7;
            color: #92400e;
            padding: 10px 15px;
            border-radius: 8px;
            margin-bottom: 10px;
            border: 1px solid #fcd34d;
        }}
        
        /* Scrollbar styling */
        .chat-container::-webkit-scrollbar {{
            width: 8px;
        }}
        
        .chat-container::-webkit-scrollbar-track {{
            background: #f1f1f1;
            border-radius: 10px;
        }}
        
        .chat-container::-webkit-scrollbar-thumb {{
            background: #888;
            border-radius: 10px;
        }}
        
        .chat-container::-webkit-scrollbar-thumb:hover {{
            background: #555;
        }}
        
        /* Responsive design */
        @media (max-width: 768px) {{
            .container {{
                max-height: 100vh;
                border-radius: 0;
            }}
            
            body {{
                padding: 0;
            }}
            
            .user-message .message-content,
            .assistant-message .message-content {{
                max-width: 95%;
            }}
            
            .chat-container {{
                padding: 20px;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{share_link.title}</h1>
            {f'<div class="description">{share_link.description}</div>' if share_link.description else ''}
            <div class="metadata">
                <span>[DATE] Created: {share_link.created_at.strftime('%B %d, %Y') if share_link.created_at else 'Unknown'}</span>
                {f'<span>[VIEWS] Views remaining: {views_remaining}</span>' if views_remaining is not None else ''}
                {f'<span>[EXPIRES] Expires: {share_link.expires_at.strftime("%B %d, %Y") if share_link.expires_at else "Never"}</span>' if share_link.expires_at else '<span>[EXPIRES] No expiration</span>'}
            </div>
        </div>
        
        <div class="chat-container">
            {f'<div class="warning">[WARNING] This link will expire after {views_remaining} more view(s)</div>' if views_remaining and views_remaining <= 5 else ''}
            {messages_html}
        </div>
        
        <div class="footer">
            <p>Shared from Knowledge Hub • {session.title}</p>
            <p style="margin-top: 5px; font-size: 12px; opacity: 0.7;">This is a read-only view of the conversation</p>
        </div>
    </div>
</body>
</html>
    '''
    
    return html


@app.get("/shared/{share_token}", tags=["Chat Sharing"])
def get_shared_chat(
    share_token: str,
    password: Optional[str] = None,
    viewer_email: Optional[str] = None,
    request: Request = None,
    db: Session = Depends(get_db),
    format: Optional[str] = "html"  # Default to HTML for browser viewing
):
    """Get a shared chat by its share token (public endpoint, no auth required)"""
    
    # Get share link
    share_link = ShareLinkService.get_share_link(
        db=db,
        share_token=share_token
    )
    
    if not share_link:
        raise HTTPException(status_code=404, detail="Share link not found or expired")
    
    # Verify access permissions
    if not ShareLinkService.verify_share_access(
        share_link=share_link,
        viewer_email=viewer_email,
        password=password
    ):
        raise HTTPException(status_code=403, detail="Access denied. Invalid password or permissions.")
    
    # Log access
    ip_address = request.client.host if request else "unknown"
    user_agent = request.headers.get("user-agent", "unknown") if request else "unknown"
    referrer = request.headers.get("referer", None) if request else None
    
    ShareLinkService.record_access(
        db=db,
        share_link=share_link,
        ip_address=ip_address,
        user_agent=user_agent,
        referrer=referrer,
        viewer_email=viewer_email
    )
    
    # Get chat session with messages
    session = db.query(ChatSession).filter(
        ChatSession.id == share_link.chat_session_id
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Format response
    messages = []
    for msg in session.messages:
        message_data = {
            "id": msg.id,
            "content": msg.content,
            "sender": msg.sender,
            "timestamp": msg.timestamp.isoformat(),
            "message_type": msg.message_type
        }
        
        # Include citations if available with sequential numbering
        if msg.citations:
            message_data["citations"] = [
                {
                    "id": idx + 1,  # Sequential numbering for display
                    "db_id": citation.id,  # Keep database ID
                    "file_name": citation.file_name,
                    "source_url": citation.source_url,
                    "chunk_content": citation.chunk_content
                }
                for idx, citation in enumerate(msg.citations)
            ]
        
        messages.append(message_data)
    
    # Calculate views remaining
    views_remaining = None
    if share_link.max_views:
        views_remaining = share_link.max_views - share_link.current_views
    
    # Check if request wants JSON (from fetch API or explicit format)
    accept_header = request.headers.get("accept", "") if request else ""
    user_agent = request.headers.get("user-agent", "") if request else ""
    
    # Return JSON if:
    # 1. Accept header explicitly asks for application/json
    # 2. Format parameter is set to "json"
    # 3. Request is from XMLHttpRequest/fetch (not a direct browser navigation)
    is_json_request = (
        "application/json" in accept_header or 
        format == "json" or
        "XMLHttpRequest" in user_agent
    )
    
    if not is_json_request:
        # Generate HTML response for browser viewing
        html_content = generate_shared_chat_html(
            share_link=share_link,
            session=session,
            messages=messages,
            views_remaining=views_remaining
        )
        return HTMLResponse(content=html_content)
    
    # Return JSON for API calls
    return {
        "title": share_link.title,
        "description": share_link.description,
        "chat_session": {
            "id": session.id,
            "title": session.title,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
            "messages": messages
        },
        "allow_comments": share_link.allow_comments,
        "views_remaining": views_remaining,
        "created_at": share_link.created_at.isoformat() if share_link.created_at else None,
        "expires_at": share_link.expires_at.isoformat() if share_link.expires_at else None
    }


@app.post("/shared/{share_token}/comments", tags=["Chat Sharing"])
def add_comment_to_shared_chat(
    share_token: str,
    request: AddCommentRequest,
    db: Session = Depends(get_db)
):
    """Add a comment to a shared chat"""
    
    # Find share link by token
    share_link = db.query(ShareLink).filter(
        ShareLink.share_token == share_token,
        ShareLink.is_active == True
    ).first()
    
    if not share_link:
        raise HTTPException(status_code=404, detail="Share link not found")
    
    if not share_link.allow_comments:
        raise HTTPException(status_code=403, detail="Comments are not allowed on this share")
    
    # Add comment
    comment = ShareLinkService.add_comment(
        db=db,
        share_link_id=share_link.id,
        author_name=request.author_name,
        content=request.content,
        author_email=request.author_email
    )
    
    return {
        "id": comment.id,
        "author_name": comment.author_name,
        "content": comment.content,
        "created_at": comment.created_at.isoformat()
    }


@app.get("/chats/{session_id}/shares", tags=["Chat Sharing"])
def list_chat_share_links(
    session_id: int,
    include_expired: bool = False,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """List all share links for a chat session"""
    
    # Verify chat session belongs to user
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == current_user.email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Get share links
    query = db.query(ShareLink).filter(ShareLink.chat_session_id == session_id)
    
    if not include_expired:
        query = query.filter(ShareLink.is_active == True)
    
    share_links = query.order_by(ShareLink.created_at.desc()).all()
    
    # Format response
    base_url = os.getenv("FRONTEND_URL", "http://localhost:3002")
    
    return {
        "share_links": [
            {
                "id": link.id,
                "share_url": f"http://localhost:3000/shared/{link.share_token}",
                "title": link.title,
                "description": link.description,
                "is_active": link.is_active,
                "created_at": link.created_at.isoformat(),
                "expires_at": link.expires_at.isoformat() if link.expires_at else None,
                "current_views": link.current_views,
                "max_views": link.max_views,
                "allow_comments": link.allow_comments,
                "require_password": link.require_password,
                "last_accessed": link.last_accessed.isoformat() if link.last_accessed else None
            }
            for link in share_links
        ]
    }


@app.delete("/shares/{share_id}", tags=["Chat Sharing"])
def revoke_share_link(
    share_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Revoke a share link"""
    
    # Get user
    user = db.query(User).filter(User.email == current_user.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Revoke share link
    success = ShareLinkService.revoke_share_link(
        db=db,
        user_id=user.id,
        share_link_id=share_id
    )
    
    if not success:
        raise HTTPException(status_code=404, detail="Share link not found")
    
    return {"message": "Share link revoked successfully"}


@app.get("/shares/{share_id}/analytics", tags=["Chat Sharing"])
def get_share_analytics(
    share_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get analytics for a share link"""
    
    # Get user
    user = db.query(User).filter(User.email == current_user.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Get analytics
    analytics = ShareLinkService.get_share_analytics(
        db=db,
        user_id=user.id,
        share_link_id=share_id
    )
    
    return analytics


# ==================== EXPORT ENDPOINTS ====================

class ExportChatRequest(BaseModel):
    """Request model for exporting chats"""
    format: str  # json, markdown, html, pdf, docx, csv, excel
    include_metadata: bool = True
    include_timestamps: bool = True
    include_citations: bool = True
    include_focus_files: bool = True
    dark_mode: bool = True  # For HTML export


class BulkExportRequest(BaseModel):
    """Request model for bulk export"""
    session_ids: List[int]
    formats: List[str]  # Multiple formats for ZIP export
    include_metadata: bool = True


@app.post("/chats/{session_id}/export", tags=["Chat Export"])
def export_single_chat(
    session_id: int,
    request: ExportChatRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Export a single chat session in the specified format"""
    
    # Verify chat session belongs to user
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == current_user.email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Prepare session data
    session_data = {
        "id": session.id,
        "title": session.title,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
        "is_focus_mode": session.is_focus_mode,
        "focus_files": session.focus_files or [],
        "is_pinned": session.is_pinned,
        "tags": session.tags or [],
        "messages": []
    }
    
    # Add messages
    for msg in session.messages:
        message_data = {
            "sender": msg.sender,
            "content": msg.content,
            "timestamp": msg.timestamp.isoformat(),
            "message_type": msg.message_type
        }
        
        if request.include_citations and msg.citations:
            message_data["citations"] = [
                {
                    "file_name": citation.file_name,
                    "source_url": citation.source_url,
                    "chunk_content": citation.chunk_content
                }
                for citation in msg.citations
            ]
        
        session_data["messages"].append(message_data)
    
    # Export based on format
    if request.format == "json":
        content = ExportService.export_to_json(
            [session_data],
            include_metadata=request.include_metadata,
            pretty_print=True
        )
        media_type = "application/json; charset=utf-8"
        filename = f"chat_{session_id}_{dt.now().strftime('%Y%m%d_%H%M%S')}.json"
        
    elif request.format == "markdown":
        content = ExportService.export_to_markdown(
            [session_data],
            include_toc=False
        )
        media_type = "text/markdown; charset=utf-8"
        filename = f"chat_{session_id}_{dt.now().strftime('%Y%m%d_%H%M%S')}.md"
        
    elif request.format == "html":
        content = ExportService.export_to_html(
            [session_data],
            include_styling=True,
            dark_mode=request.dark_mode
        )
        media_type = "text/html; charset=utf-8"
        filename = f"chat_{session_id}_{dt.now().strftime('%Y%m%d_%H%M%S')}.html"
        
    elif request.format == "csv":
        content = ExportService.export_to_csv([session_data])
        media_type = "text/csv; charset=utf-8"
        filename = f"chat_{session_id}_{dt.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
    elif request.format == "docx":
        docx_buffer = ExportService.export_to_docx([session_data])
        return StreamingResponse(
            docx_buffer,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f"attachment; filename=chat_{session_id}_{dt.now().strftime('%Y%m%d_%H%M%S')}.docx"
            }
        )
        
    elif request.format == "excel":
        excel_buffer = ExportService.export_to_excel([session_data])
        return StreamingResponse(
            excel_buffer,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f"attachment; filename=chat_{session_id}_{dt.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            }
        )
        
    elif request.format == "pdf":
        # Since PDF generation requires external tools, convert to HTML with print-friendly styling
        html_content = ExportService.export_to_html(
            [session_data],
            include_styling=True,
            dark_mode=request.dark_mode
        )
        
        # Return HTML with PDF-like styling that can be printed to PDF
        return Response(
            content=html_content,
            media_type="text/html; charset=utf-8",
            headers={
                "Content-Disposition": f"attachment; filename=chat_{session_id}_{dt.now().strftime('%Y%m%d_%H%M%S')}.html"
            }
        )
    
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported export format: {request.format}")
    
    # Return text-based formats
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )


@app.post("/chats/export-bulk", tags=["Chat Export"])
def export_multiple_chats(
    request: BulkExportRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Export multiple chat sessions as a ZIP file"""
    
    # Verify all sessions belong to user
    sessions = db.query(ChatSession).filter(
        ChatSession.id.in_(request.session_ids),
        ChatSession.user_email == current_user.email
    ).all()
    
    if len(sessions) != len(request.session_ids):
        raise HTTPException(status_code=404, detail="One or more chat sessions not found")
    
    # Prepare sessions data
    sessions_data = []
    for session in sessions:
        session_data = {
            "id": session.id,
            "title": session.title,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
            "is_focus_mode": session.is_focus_mode,
            "focus_files": session.focus_files or [],
            "is_pinned": session.is_pinned,
            "tags": session.tags or [],
            "messages": []
        }
        
        # Add messages
        for msg in session.messages:
            message_data = {
                "sender": msg.sender,
                "content": msg.content,
                "timestamp": msg.timestamp.isoformat(),
                "message_type": msg.message_type
            }
            
            if msg.citations:
                message_data["citations"] = [
                    {
                        "file_name": citation.file_name,
                        "source_url": citation.source_url,
                        "chunk_content": citation.chunk_content
                    }
                    for citation in msg.citations
                ]
            
            session_data["messages"].append(message_data)
        
        sessions_data.append(session_data)
    
    # Create batch export ZIP
    zip_buffer = ExportService.create_batch_export(
        sessions_data,
        formats=request.formats
    )
    
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename=chat_export_{dt.now().strftime('%Y%m%d_%H%M%S')}.zip"
        }
    )


@app.get("/export-formats", tags=["Chat Export"])
def get_available_export_formats():
    """Get available export formats and their descriptions"""
    
    return {
        "formats": [
            {
                "id": "json",
                "name": "JSON",
                "description": "Machine-readable format, preserves all data",
                "mime_type": "application/json",
                "extension": ".json"
            },
            {
                "id": "markdown",
                "name": "Markdown",
                "description": "Lightweight markup format, good for documentation",
                "mime_type": "text/markdown",
                "extension": ".md"
            },
            {
                "id": "html",
                "name": "HTML",
                "description": "Web page format with styling",
                "mime_type": "text/html",
                "extension": ".html"
            },
            {
                "id": "pdf",
                "name": "PDF",
                "description": "Portable document format for printing",
                "mime_type": "application/pdf",
                "extension": ".pdf",
                "requires_install": "wkhtmltopdf"
            },
            {
                "id": "docx",
                "name": "Word Document",
                "description": "Microsoft Word format",
                "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "extension": ".docx"
            },
            {
                "id": "csv",
                "name": "CSV",
                "description": "Comma-separated values, good for data analysis",
                "mime_type": "text/csv",
                "extension": ".csv"
            },
            {
                "id": "excel",
                "name": "Excel",
                "description": "Microsoft Excel format with formatting",
                "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "extension": ".xlsx"
            }
        ]
    }


# ============== Chat V2 Endpoints (Complete Rewrite) ==============

# V2 Pydantic Models
class ChatSessionV2Request(BaseModel):
    title: Optional[str] = "New Conversation"
    mode: str = "general"  # 'general' or 'research'

class FileSearchRequest(BaseModel):
    query: str
    session_id: int
    chat_history: Optional[List[Dict]] = []

class FocusSessionRequest(BaseModel):
    name: str
    files: List[Dict]  # [{file_id, file_name, file_type}]

class ChatMessageV2Request(BaseModel):
    content: str
    sender: str
    message_type: str = "text"
    focus_session_id: Optional[int] = None

class FilePreviewRequest(BaseModel):
    file_id: str
    chunk_text: str
    context_lines: int = 10
    question: Optional[str] = None  # The question that led to this citation

@app.post("/api/v2/chat/sessions", tags=["Chat V2"])
def create_chat_session_v2(
    request: ChatSessionV2Request,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Create a new chat session with mode support."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    session = ChatSession(
        user_email=user_email,
        title=request.title,
        mode=request.mode
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    
    return {
        "id": session.id,
        "title": session.title,
        "mode": session.mode,
        "created_at": session.created_at,
        "updated_at": session.updated_at
    }

@app.get("/api/v2/chat/sessions", tags=["Chat V2"])
def list_chat_sessions_v2(
    mode: Optional[str] = None,
    days: int = 15,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """List chat sessions with optional filtering."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    query = db.query(ChatSession).filter(ChatSession.user_email == user_email)
    
    if mode:
        query = query.filter(ChatSession.mode == mode)
    
    # Filter by days for research mode
    if mode == "research" and days:
        from datetime import datetime, timedelta
        cutoff_date = datetime.now() - timedelta(days=days)
        query = query.filter(ChatSession.created_at >= cutoff_date)
    
    sessions = query.order_by(ChatSession.updated_at.desc()).all()
    
    return {
        "sessions": [
            {
                "id": s.id,
                "title": s.title,
                "mode": s.mode,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
                "message_count": len(s.messages),
                "has_focus_sessions": len(s.focus_sessions) > 0 if hasattr(s, 'focus_sessions') else False
            }
            for s in sessions
        ]
    }

@app.get("/api/v2/chat/sessions/{session_id}", tags=["Chat V2"])
def get_chat_session_v2(
    session_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Get detailed chat session with messages and focus sessions."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get messages with citations
    messages = []
    for msg in session.messages:
        # Number citations 1, 2, 3... for display (matching how they appear in message text)
        citations = [
            {
                "id": idx + 1,  # Use sequential numbering for display
                "db_id": c.id,  # Keep database ID for reference
                "file_name": c.file_name,
                "file_id": c.file_id,
                "chunk_content": c.chunk_content,
                "highlight_start": c.highlight_start,
                "highlight_end": c.highlight_end
            }
            for idx, c in enumerate(msg.citations)
        ]
        
        messages.append({
            "id": msg.id,
            "content": msg.content,
            "sender": msg.sender,
            "timestamp": msg.timestamp,
            "message_type": msg.message_type,
            "focus_session_id": msg.focus_session_id,
            "citations": citations
        })
    
    # Get focus sessions if research mode
    focus_sessions = []
    if session.mode == "research" and hasattr(session, 'focus_sessions'):
        for fs in session.focus_sessions:
            focus_sessions.append({
                "id": fs.id,
                "name": fs.name,
                "focus_files": fs.focus_files,
                "state": fs.state,
                "created_at": fs.created_at,
                "closed_at": fs.closed_at,
                "message_count": len([m for m in session.messages if m.focus_session_id == fs.id])
            })
    
    return {
        "id": session.id,
        "title": session.title,
        "mode": session.mode,
        "created_at": session.created_at,
        "updated_at": session.updated_at,
        "messages": messages,
        "focus_sessions": focus_sessions,
        "search_results": session.search_results or []  # Include saved search results
    }

@app.post("/api/v2/chat/file-search", tags=["Chat V2"])
async def search_files_v2(
    request: FileSearchRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """LLM-powered file search for research mode."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Verify session exists and is research mode
    session = db.query(ChatSession).filter(
        ChatSession.id == request.session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if session.mode != "research":
        raise HTTPException(status_code=400, detail="File search only available in research mode")
    
    # Perform LLM-powered search
    search_results = llm_powered_file_search(
        query=request.query,
        user_email=user_email,
        chat_history=request.chat_history,
        limit=3
    )
    
    # Save search query as a message
    search_message = ChatMessage(
        session_id=request.session_id,
        content=request.query,
        sender="user",
        message_type="file_search"
    )
    db.add(search_message)
    db.commit()
    
    # Save search results as assistant message with "files"
    if search_results["status"] == "success" and search_results["files"]:
        files_description = "I found these relevant files based on your description:\n\n"
        for i, file in enumerate(search_results["files"], 1):
            files_description += f"{i}. **{file['file_name']}**\n"
            files_description += f"   {file['description']}\n"
            files_description += f"   Relevance: {file['relevance_score']}\n\n"
        
        result_message = ChatMessage(
            session_id=request.session_id,
            content=files_description,
            sender="assistant",
            message_type="file_search"
        )
        db.add(result_message)
        
        # Add file info as citations for pinning capability
        db.commit()
        db.refresh(result_message)
        
        for file in search_results["files"]:
            citation = ChatCitation(
                message_id=result_message.id,
                file_name=file["file_name"],
                file_id=file["file_id"],
                chunk_content=json.dumps(file["preview_chunks"][:1]) if file.get("preview_chunks") else None
            )
            db.add(citation)
        
        db.commit()
        db.refresh(result_message)
        
        search_results["message_id"] = result_message.id
    
    return search_results

@app.post("/api/v2/chat/sessions/{session_id}/focus", tags=["Chat V2"])
def create_focus_session(
    session_id: int,
    request: FocusSessionRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Create a new focus session within a research chat."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Verify session
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session or session.mode != "research":
        raise HTTPException(status_code=400, detail="Invalid session or not research mode")
    
    # Close any active focus sessions
    active_focus = db.query(FocusSession).filter(
        FocusSession.chat_session_id == session_id,
        FocusSession.state == "active"
    ).first()
    
    if active_focus:
        active_focus.state = "closed"
        active_focus.closed_at = func.now()
    
    # Create new focus session
    focus_session = FocusSession(
        chat_session_id=session_id,
        name=request.name,
        focus_files=request.files,
        state="active"
    )
    
    db.add(focus_session)
    db.commit()
    db.refresh(focus_session)
    
    return {
        "id": focus_session.id,
        "name": focus_session.name,
        "focus_files": focus_session.focus_files,
        "state": focus_session.state,
        "created_at": focus_session.created_at
    }

@app.post("/api/v2/chat/focus/{focus_id}/close", tags=["Chat V2"])
def close_focus_session(
    focus_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Close a focus session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Get focus session with user verification
    focus_session = db.query(FocusSession).join(ChatSession).filter(
        FocusSession.id == focus_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not focus_session:
        raise HTTPException(status_code=404, detail="Focus session not found")
    
    focus_session.state = "closed"
    focus_session.closed_at = func.now()
    db.commit()
    
    return {"status": "success", "message": "Focus session closed"}

@app.delete("/api/v2/chat/focus/{focus_id}", tags=["Chat V2"])
def delete_focus_session(
    focus_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Delete a focus session permanently."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Get focus session with user verification
    focus_session = db.query(FocusSession).join(ChatSession).filter(
        FocusSession.id == focus_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not focus_session:
        raise HTTPException(status_code=404, detail="Focus session not found")
    
    # Delete the focus session
    db.delete(focus_session)
    db.commit()
    
    return {"status": "success", "message": "Focus session deleted"}

@app.post("/api/v2/chat/focus/{focus_id}/reenter", tags=["Chat V2"])
def reenter_focus_session(
    focus_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Re-enter a previously closed focus session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Get the focus session
    focus_session = db.query(FocusSession).filter(
        FocusSession.id == focus_id
    ).first()
    
    if not focus_session:
        raise HTTPException(status_code=404, detail="Focus session not found")
    
    # Verify the parent chat session belongs to the user
    chat_session = db.query(ChatSession).filter(
        ChatSession.id == focus_session.chat_session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not chat_session:
        raise HTTPException(status_code=403, detail="Access denied")
    
    # Close any currently active focus sessions for this chat
    db.query(FocusSession).filter(
        FocusSession.chat_session_id == chat_session.id,
        FocusSession.state == "active"
    ).update({"state": "closed", "closed_at": func.now()})
    
    # Reactivate the selected focus session
    focus_session.state = "active"
    focus_session.closed_at = None
    db.commit()
    db.refresh(focus_session)
    
    return {
        "status": "success",
        "focus_session": {
            "id": focus_session.id,
            "name": focus_session.name,
            "focus_files": focus_session.focus_files,
            "state": focus_session.state,
            "created_at": focus_session.created_at
        }
    }

@app.put("/api/v2/chat/focus/{focus_id}/files", tags=["Chat V2"])
def add_files_to_focus_session(
    focus_id: int,
    request: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Add more files to an existing focus session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Get the focus session
    focus_session = db.query(FocusSession).filter(
        FocusSession.id == focus_id
    ).first()
    
    if not focus_session:
        raise HTTPException(status_code=404, detail="Focus session not found")
    
    # Verify the parent chat session belongs to the user
    chat_session = db.query(ChatSession).filter(
        ChatSession.id == focus_session.chat_session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not chat_session:
        raise HTTPException(status_code=403, detail="Access denied")
    
    # Add new files to the focus session
    new_files = request.get("files", [])
    if new_files:
        # Create a new list to ensure SQLAlchemy detects the change
        current_files = focus_session.focus_files or []
        
        # Create a set of existing files using both file_id and file_name for deduplication
        existing_files = set()
        for f in current_files:
            # Use file_name as the primary identifier since file_id might be empty
            if f.get("file_name"):
                existing_files.add(f.get("file_name"))
            elif f.get("file_id"):
                existing_files.add(f.get("file_id"))
        
        # Build a new list with existing plus new unique files
        updated_files = list(current_files)
        for file in new_files:
            # Check if file is not already in the focus session
            file_identifier = file.get("file_name") or file.get("file_id")
            if file_identifier and file_identifier not in existing_files:
                updated_files.append(file)
                existing_files.add(file_identifier)  # Add to set to prevent duplicates in same request
        
        # Reassign the entire list to trigger SQLAlchemy's dirty flag for JSON columns
        focus_session.focus_files = updated_files
        db.commit()
        db.refresh(focus_session)
    
    return {
        "status": "success",
        "focus_session": {
            "id": focus_session.id,
            "name": focus_session.name,
            "focus_files": focus_session.focus_files,
            "state": focus_session.state
        }
    }

@app.get("/api/v2/files/download/{filename:path}", tags=["Files"])
async def download_file(
    filename: str,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Download a file from MinIO with proper content type."""
    import mimetypes
    
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Get MinIO client
    minio_client = Minio(
        os.getenv("MINIO_ENDPOINT", "localhost:9000"),
        access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
        secure=False
    )
    
    try:
        # Try different key formats including new categorized structure
        bucket_name = "documents"
        possible_keys = [
            filename,  # Original filename
            f"{user_email}/{filename}",  # Legacy path
            f"{user_email}/google_drive/{filename}",  # New Google Drive path
            f"{user_email}/onedrive/{filename}",  # New OneDrive path
            f"{user_email}/gmail/{filename}",  # New Gmail path
            f"{user_email}/manual_uploads/{filename}",  # New manual uploads path
            f"{user_email}_{filename}",  # With user email underscore
            filename.replace(" ", "_"),  # Spaces replaced with underscores
            f"{user_email}/{filename.replace(' ', '_')}",  # Combined legacy
            f"{user_email}/google_drive/{filename.replace(' ', '_')}",  # New paths with underscores
            f"{user_email}/onedrive/{filename.replace(' ', '_')}",
            f"{user_email}/gmail/{filename.replace(' ', '_')}",
            f"{user_email}/manual_uploads/{filename.replace(' ', '_')}"
        ]
        
        file_data = None
        actual_key = None
        
        # Try each possible key format
        for key in possible_keys:
            try:
                response = minio_client.get_object(bucket_name, key)
                file_data = response.read()
                response.close()
                response.release_conn()
                actual_key = key
                break
            except:
                continue
        
        if not file_data:
            # If still not found, list objects to find the actual key
            objects = minio_client.list_objects(bucket_name, prefix=user_email)
            for obj in objects:
                if filename in obj.object_name or obj.object_name.endswith(filename):
                    response = minio_client.get_object(bucket_name, obj.object_name)
                    file_data = response.read()
                    response.close()
                    response.release_conn()
                    actual_key = obj.object_name
                    break
        
        if not file_data:
            raise HTTPException(status_code=404, detail=f"File not found: {filename}")
        
        # Determine content type based on file extension
        content_type, _ = mimetypes.guess_type(filename)
        if not content_type:
            # Default content types for common formats
            ext = filename.lower().split('.')[-1] if '.' in filename else ''
            content_types = {
                'pdf': 'application/pdf',
                'doc': 'application/msword',
                'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                'xls': 'application/vnd.ms-excel',
                'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                'ppt': 'application/vnd.ms-powerpoint',
                'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
                'txt': 'text/plain',
                'csv': 'text/csv',
                'json': 'application/json',
                'xml': 'application/xml',
                'html': 'text/html',
                'jpg': 'image/jpeg',
                'jpeg': 'image/jpeg',
                'png': 'image/png',
                'gif': 'image/gif',
                'svg': 'image/svg+xml',
                'mp3': 'audio/mpeg',
                'mp4': 'video/mp4',
                'zip': 'application/zip',
                'rar': 'application/x-rar-compressed'
            }
            content_type = content_types.get(ext, 'application/octet-stream')
        
        # Return file with proper content type
        return Response(
            content=file_data,
            media_type=content_type,
            headers={
                "Content-Disposition": f'inline; filename="{filename}"',
                "Cache-Control": "public, max-age=3600"
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"File not found: {str(e)}")

@app.post("/api/v2/chat/ask", tags=["Chat V2"])
async def ask_question_v2(
    request: AskRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Universal Q&A endpoint for both general and focused modes."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Get session details
    session = None
    focus_session = None
    
    if request.session_id:
        session = db.query(ChatSession).filter(
            ChatSession.id == request.session_id,
            ChatSession.user_email == user_email
        ).first()
        
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        # Check for active focus session
        if session.mode == "research":
            focus_session = db.query(FocusSession).filter(
                FocusSession.chat_session_id == session.id,
                FocusSession.state == "active"
            ).first()
    
    # Save user question
    user_message = ChatMessage(
        session_id=request.session_id,
        content=request.question,
        sender="user",
        message_type="query",
        focus_session_id=focus_session.id if focus_session else None
    )
    db.add(user_message)
    db.commit()
    
    # Determine which Q&A function to use
    if focus_session:
        # Use focused Q&A with focus session files
        result = answer_from_focused_files(
            question=request.question,
            chat_history=request.chat_history,
            focus_files=focus_session.focus_files,
            user_email=user_email,
            focus_session_id=focus_session.id
        )
    else:
        # Use general knowledge base Q&A
        result = answer_general_knowledge_base(
            question=request.question,
            chat_history=request.chat_history,
            user_email=user_email,
            session_id=request.session_id
        )
    
    # Save assistant response with citations
    assistant_message = ChatMessage(
        session_id=request.session_id,
        content=result["answer"],
        sender="assistant",
        message_type="response",
        focus_session_id=focus_session.id if focus_session else None
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)
    
    # Add citations and build response with db_ids
    citations_with_ids = []
    if result.get("citations"):
        for idx, citation_data in enumerate(result["citations"], 1):
            citation = ChatCitation(
                message_id=assistant_message.id,
                file_name=citation_data.get("file_name", ""),
                file_id=citation_data.get("file_id"),
                chunk_content=citation_data.get("chunk_content"),
                highlight_start=citation_data.get("highlight_start"),
                highlight_end=citation_data.get("highlight_end")
            )
            db.add(citation)
            db.flush()  # Flush to get the ID without committing
            
            # Add citation with both display ID and database ID
            citations_with_ids.append({
                "id": idx,  # Display ID (1, 2, 3...)
                "db_id": citation.id,  # Actual database ID
                "file_name": citation_data.get("file_name", ""),
                "file_id": citation_data.get("file_id"),
                "chunk_content": citation_data.get("chunk_content"),
                "highlight_start": citation_data.get("highlight_start"),
                "highlight_end": citation_data.get("highlight_end")
            })
        
        db.commit()
        db.refresh(assistant_message)
    
    # Update session timestamp
    session.updated_at = func.now()
    db.commit()
    
    return {
        "answer": result["answer"],
        "citations": citations_with_ids,  # Return citations with db_ids
        "message_id": assistant_message.id,
        "focus_session_id": focus_session.id if focus_session else None,
        "mode": "focused" if focus_session else "general"
    }

@app.post("/api/v2/chat/file-preview", tags=["Chat V2"])
def get_file_preview_v2(
    request: FilePreviewRequest,
    current_user: User = Depends(get_current_user_dependency)
):
    """Get file preview with text highlighting."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    preview = get_file_preview_with_highlights(
        file_id=request.file_id,
        chunk_text=request.chunk_text,
        user_email=user_email,
        context_lines=request.context_lines,
        question=request.question  # Pass the question for context-aware highlighting
    )
    
    if preview["status"] != "success":
        raise HTTPException(status_code=404, detail=preview.get("message", "Preview not available"))
    
    return preview

@app.delete("/api/v2/chat/sessions/{session_id}", tags=["Chat V2"])
def delete_chat_session_v2(
    session_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Delete a chat session and all related data."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    db.delete(session)
    db.commit()
    
    return {"status": "success", "message": "Session deleted"}

@app.post("/api/v2/chat/sessions/{session_id}/export", tags=["Chat V2"])
def export_chat_session_v2(
    session_id: int,
    request: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Export a chat session in the specified format (markdown, pdf, json)."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Use the existing export function
    export_request = ExportChatRequest(
        format=request.get("format", "markdown"),
        include_metadata=request.get("include_metadata", True),
        include_timestamps=request.get("include_timestamps", True),
        include_citations=request.get("include_citations", True),
        include_focus_files=request.get("include_focus_files", True),
        dark_mode=request.get("dark_mode", True)
    )
    
    return export_single_chat(session_id, export_request, current_user, db)

@app.post("/api/v2/chat/sessions/{session_id}/share", tags=["Chat V2"])
def share_chat_session_v2(
    session_id: int,
    request: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Create a shareable link for a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Get user ID
    user = db.query(User).filter(User.email == user_email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Verify chat session exists and belongs to user
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    # Convert hours to days for the service
    expires_in_days = None
    expires_in_hours = request.get("expires_in_hours", 168)
    if expires_in_hours:
        expires_in_days = expires_in_hours / 24
    
    # Hash password if provided
    password_hash = None
    if request.get("require_password") and request.get("password"):
        from security import hash_password
        password_hash = hash_password(request.get("password"))
    
    # Create share link
    share_link = ShareLinkService.create_share_link(
        db=db,
        user_id=user.id,
        chat_session_id=session_id,
        title=request.get("title", "Shared Chat"),
        description=request.get("description"),
        expires_in_days=expires_in_days,
        max_views=request.get("max_views"),
        allow_comments=request.get("allow_comments", False),
        require_password=request.get("require_password", False),
        password_hash=password_hash,
        allowed_emails=request.get("allowed_emails")
    )
    
    # Build share URL
    # Build share URL - point to frontend for React app, backend will handle direct access
    base_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
    share_url = f"{base_url}/shared/{share_link.share_token}"
    
    return {
        "id": share_link.id,
        "share_url": share_url,
        "share_token": share_link.share_token,
        "title": share_link.title,
        "expires_at": share_link.expires_at.isoformat() if share_link.expires_at else None,
        "max_views": share_link.max_views,
        "allow_comments": share_link.allow_comments,
        "require_password": share_link.require_password
    }

class RenameSessionRequest(BaseModel):
    title: str

class UpdateSearchResultsRequest(BaseModel):
    search_results: List[Dict]

@app.put("/api/v2/chat/sessions/{session_id}/search-results", tags=["Chat V2"])
def update_session_search_results(
    session_id: int,
    request: UpdateSearchResultsRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Update search results for a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session.search_results = request.search_results
    session.updated_at = func.now()
    db.commit()
    
    return {"status": "success", "search_results_count": len(request.search_results)}

@app.put("/api/v2/chat/sessions/{session_id}/rename", tags=["Chat V2"])
def rename_chat_session_v2(
    session_id: int,
    request: RenameSessionRequest,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Rename a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session.title = request.title
    session.updated_at = func.now()
    db.commit()
    
    return {"status": "success", "title": request.title}

@app.get("/")
def read_root():
    return {"message": "Welcome to the Knowledge Hub API"}




# Citation Management Endpoints
@app.delete("/api/v2/chat/citations/{citation_id}", tags=["Chat V2"])
def delete_citation(
    citation_id: int,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Delete a specific citation from a chat message."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Find and delete the citation
    citation = db.query(ChatCitation).filter(
        ChatCitation.id == citation_id
    ).first()
    
    if not citation:
        raise HTTPException(status_code=404, detail="Citation not found")
    
    # Verify the citation belongs to the user's message
    message = db.query(ChatMessage).join(ChatSession).filter(
        ChatMessage.id == citation.message_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not message:
        raise HTTPException(status_code=403, detail="Not authorized to delete this citation")
    
    db.delete(citation)
    db.commit()
    
    return {"status": "success", "message": "Citation deleted"}


@app.delete("/api/v2/chat/citations/file/{session_id}/{file_name}", tags=["Chat V2"])
def delete_file_citations(
    session_id: int,
    file_name: str,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Delete all citations from a specific file in a chat session."""
    user_email = current_user.email
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Verify session belongs to user
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_email == user_email
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Delete all citations with this file_name in this session's messages
    deleted_count = db.query(ChatCitation).filter(
        ChatCitation.message_id.in_(
            db.query(ChatMessage.id).filter(ChatMessage.session_id == session_id)
        ),
        ChatCitation.file_name == file_name
    ).delete(synchronize_session=False)
    
    db.commit()
    
    return {
        "status": "success", 
        "message": f"Deleted {deleted_count} citations from {file_name}"
    }


# Model Management Endpoints
from model_management import get_available_models as get_models_list, select_model as switch_model

@app.get("/api/models", tags=["Model Management"])
def get_available_models(
    current_user: User = Depends(get_current_user_dependency)
):
    """Get list of available Ollama models and current model."""
    return get_models_list()


@app.post("/api/models/select", tags=["Model Management"])
def select_model(
    request: dict,
    current_user: User = Depends(get_current_user_dependency),
    db: Session = Depends(get_db)
):
    """Select and update the active Ollama model."""
    model_name = request.get("model")
    user_email = current_user.email
    
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    return switch_model(model_name, user_email)

