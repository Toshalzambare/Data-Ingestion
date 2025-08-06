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
from celery_worker import ingest_file_task, ingest_url_task, initial_drive_sync_task,delta_drive_sync_task
from fastapi.responses import RedirectResponse
from google_auth import get_google_auth_url, get_google_tokens
from jose import jwt, JOSEError
from fastapi import Request, Response, Depends, HTTPException, status
from datetime import datetime, timedelta, timezone
from google_services import list_drive_files
from database import create_db_and_tables
from sqlalchemy.orm import Session
from fastapi import Depends
from database import SessionLocal
from models import User
from security import encrypt_token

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

app = FastAPI(title="Knowledge Hub API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class Query(BaseModel): question: str
class FilenameRequest(BaseModel): filename: str
class UrlRequest(BaseModel):
    url: str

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

def get_current_user_optional(request: Request) -> dict | None:
    token = request.cookies.get("session_token")
    if not token:
        return None
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
        return {"email": payload.get("sub")}
    except JOSEError:
        return None


def get_google_credentials(request: Request):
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
        # We stored the Google tokens in the JWT when the user logged in.
        # Now, we decode the JWT to get them back.
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
        
        # This is where we would typically load the full credentials saved in our DB.
        # For now, we'll just return the email as an identifier.
        # In the next step, we'll build a proper DB store for the refresh_token.
        return {"email": payload.get("sub")} 

    except JOSEError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )

# --- API Endpoints ---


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
        
        # Trigger the initial sync task in the background
        initial_drive_sync_task.delay(user_email)

    db.refresh(db_user)
    
    # --- DATABASE LOGIC ENDS HERE ---

    # Create the session token (JWT)
    jwt_payload = {
        "sub": db_user.email,
        "name": db_user.name,
        "picture": user_info.get("picture"),
        "exp": datetime.now(timezone.utc) + timedelta(days=7)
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
        max_age=60*60*24*7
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

@app.get("/drive/synced-files", tags=["Google Drive"])
def get_synced_drive_files(current_user: dict = Depends(get_google_credentials)):
    """
    Gets a list of all Google Drive files that have been synced for the
    currently logged-in user.
    """
    user_email = current_user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

    # This filter will find all vector points that belong to the current user
    # AND have a 'google_file_id', indicating they came from Google Drive.
    user_drive_filter = rest.Filter(must=[
        rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
        # This clause checks that the 'google_file_id' key exists and is not null/empty.
        rest.Filter(
            must_not=[
                # CHANGE 'IsEmpty' to 'PayloadField' on the next line
                rest.IsEmptyCondition(is_empty=rest.PayloadField(key="metadata.google_file_id"))
            ]
        )
    ])
    # --- END REPLACEMENT ---

    try:
        # We need to scan both collections
        text_points, _ = qdrant_client_instance.scroll(
            collection_name=TEXT_COLLECTION_NAME, scroll_filter=user_drive_filter, limit=10000
        )
        media_points, _ = qdrant_client_instance.scroll(
            collection_name=MEDIA_COLLECTION_NAME, scroll_filter=user_drive_filter, limit=10000
        )

        all_points = text_points + media_points
        
        # We use a dictionary to get a unique list of files based on their Google fileId.
        unique_files = {}
        for point in all_points:
            metadata = point.payload.get("metadata", {})
            file_id = metadata.get("google_file_id")
            if file_id and file_id not in unique_files:
                unique_files[file_id] = {
                    "id": file_id,
                    "name": metadata.get("file_name"),
                    "type": metadata.get("content_type", "document") # We can use this for icons later
                }
        
        # Return the unique files as a list
        return {"files": list(unique_files.values())}

    except Exception as e:
        print(f"ERROR getting synced files for user {user_email}: {e}")
        raise HTTPException(status_code=500, detail="Error retrieving synced files.")


@app.get("/users/me", tags=["Users"])
def get_current_user(request: Request):
    """
    Checks the session cookie and returns the current user's data.
    """
    token = request.cookies.get("session_token")
    if not token:
        return {"error": "Not authenticated"}
    
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
        return {"email": payload['sub'], "name": payload['name'], "picture": payload['picture']}
    except JOSEError:
        return {"error": "Invalid token"}
    


@app.get("/sources")
def get_sources(current_user: dict | None = Depends(get_current_user_optional)):
    # If no user is logged in, return an empty list immediately.
    if not current_user or not current_user.get("email"):
        return {"sources": []}

    user_email = current_user["email"]
    
    # Create a filter to only get points for the current user
    user_filter = rest.Filter(must=[
        rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))
    ])

    try:
        # Use the filter in our scroll requests
        text_points, _ = qdrant_client_instance.scroll(
            collection_name=TEXT_COLLECTION_NAME, 
            scroll_filter=user_filter,
            limit=10000, 
            with_payload=True
        )
        media_points, _ = qdrant_client_instance.scroll(
            collection_name=MEDIA_COLLECTION_NAME, 
            scroll_filter=user_filter,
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
    ingest_url_task.delay(request.url, user_email)
    
    return {"status": "success", "url": request.url, "message": "URL accepted for background processing."}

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
    ingest_file_task.delay(temp_file_path, user_email)
    
    return {"status": "success", "filename": file.filename, "message": "File accepted for background processing."}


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

    return {"status": "success", "deleted_filename": filename_to_delete}

@app.post("/ask")
def ask_question(query: Query):
    media_query_vector = get_clip_text_embedding(query.question)
    text_query_vector = text_embedder_model.encode(query.question).tolist()
    
    media_hits = qdrant_client_instance.search(collection_name=MEDIA_COLLECTION_NAME, query_vector=media_query_vector, limit=3)
    text_hits = qdrant_client_instance.search(collection_name=TEXT_COLLECTION_NAME, query_vector=text_query_vector, limit=3)
    
    all_hits = sorted(media_hits + text_hits, key=lambda h: h.score, reverse=True)
    
    found_docs = [{"page_content": hit.payload.get("page_content", ""), "metadata": hit.payload.get("metadata", {})} for hit in all_hits]
    return {"results": found_docs}

@app.get("/")
def read_root():
    return {"message": "Welcome to the Knowledge Hub API"}