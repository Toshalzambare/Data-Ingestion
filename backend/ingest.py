"""
Ingestion Module

Handles file processing, text extraction, embedding generation, and vector storage.
Uses centralized configuration from config.py
"""

import os
import uuid
import hashlib
import tempfile
import re
from urllib.parse import urlparse, unquote
import requests
import patoolib
from bs4 import BeautifulSoup
try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    print("Warning: Whisper not available. Audio transcription will be skipped.")
    WHISPER_AVAILABLE = False

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    print("Warning: Torch not available. Some features may be limited.")
    TORCH_AVAILABLE = False
import cv2
from PIL import Image
import io
import redis as sync_redis
import json

from transformers import CLIPProcessor, CLIPModel
from sentence_transformers import SentenceTransformer
from langchain.docstore.document import Document
from langchain_community.document_loaders import (
    PyPDFLoader, TextLoader, Docx2txtLoader, UnstructuredExcelLoader,
    UnstructuredPowerPointLoader, CSVLoader, UnstructuredFileLoader,
    UnstructuredEPubLoader, NotebookLoader
)
from langchain.text_splitter import RecursiveCharacterTextSplitter
from minio import Minio
import qdrant_client
from qdrant_client.http import models as rest

from sqlalchemy.orm import Session
from database import SessionLocal
from models import User, IndexedFile
from llm_services import get_llm_response
from gmail_services import get_email_content, get_all_message_ids
from progress_tracker import progress_tracker

# Import centralized configuration
from config import settings


# --- Constants for File Extensions ---
PLAIN_TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".css", ".html", ".sh", ".bat", ".json",
    ".xml", ".yaml", ".yml", ".sql", ".log", ".ini", ".cfg", ".go", ".java",
    ".c", ".cpp", ".cs", ".rb", ".php", ".swift", ".kt", ".ts", ".pl", ".lua", ".r"
}
DOCUMENT_EXTENSIONS = {
    ".pdf", ".docx", ".doc", ".rtf", ".odt", ".epub", ".ppt", ".pptx",
    ".xls", ".xlsx", ".csv", ".ipynb"
}
ARCHIVE_EXTENSIONS = {
    ".zip", ".rar", ".7z", ".tar", ".gz"
}

# --- CLIENTS & MODELS (using centralized config) ---
TEXT_COLLECTION_NAME = settings.text_collection_name
MEDIA_COLLECTION_NAME = settings.media_collection_name

# ML Models - Lazy loading to prevent SIGSEGV in forked Celery workers
_text_embedder_model = None
_clip_model = None
_clip_processor = None

def get_text_embedder():
    """Lazy load the text embedder model to prevent SIGSEGV in forked processes."""
    global _text_embedder_model
    if _text_embedder_model is None:
        print("--- Loading SentenceTransformer model (lazy load) ---")
        _text_embedder_model = SentenceTransformer('all-MiniLM-L6-v2')
    return _text_embedder_model

def get_clip_model():
    """Lazy load the CLIP model to prevent SIGSEGV in forked processes."""
    global _clip_model
    if _clip_model is None:
        print("--- Loading CLIP model (lazy load) ---")
        _clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
    return _clip_model

def get_clip_processor():
    """Lazy load the CLIP processor to prevent SIGSEGV in forked processes."""
    global _clip_processor
    if _clip_processor is None:
        print("--- Loading CLIP processor (lazy load) ---")
        _clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
    return _clip_processor

# Service clients using centralized config
minio_client = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_access_key,
    secret_key=settings.minio_secret_key,
    secure=settings.minio_secure
)
qdrant_client_instance = qdrant_client.QdrantClient(url=settings.qdrant_url)
sync_redis_client = sync_redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)


def init_qdrant():
    collections = ["sources_text", "sources_media"]
    
    for name in collections:
        try:
            # Check if exists
            qdrant_client_instance.get_collection(collection_name=name)
            print(f"Collection '{name}' already exists.")
        except Exception:
            print(f"Creating collection '{name}'...")
            # We use 384 dimensions for 'all-MiniLM-L6-v2' (text_embedder_model)
            # and 512 for OpenAI/CLIP models if you use them in sources_media
            vector_size = 384 if name == "sources_text" else 512
            
            qdrant_client_instance.create_collection(
                collection_name=name,
                vectors_config=rest.VectorParams(
                    size=vector_size, 
                    distance=rest.Distance.COSINE
                )
            )
            print(f"Successfully created '{name}'.")


def create_or_update_indexed_file(
    db: Session,
    user_email: str,
    file_name: str,
    file_id: str,
    source_type: str,
    source_url: str = None,
    file_size: int = None,
    content_type: str = None,
    minio_path: str = None,
    status: str = 'indexing',
    chunk_count: int = 0,
    error_message: str = None
) -> IndexedFile:
    """Create or update an IndexedFile record in PostgreSQL."""
    try:
        # Check if file already exists
        existing = db.query(IndexedFile).filter(
            IndexedFile.user_email == user_email,
            IndexedFile.file_id == file_id
        ).first()

        if existing:
            # Update existing record
            existing.file_name = file_name
            existing.source_type = source_type
            existing.source_url = source_url
            existing.file_size = file_size
            existing.content_type = content_type
            existing.minio_path = minio_path
            existing.status = status
            existing.chunk_count = chunk_count
            existing.error_message = error_message
            db.commit()
            db.refresh(existing)
            print(f"Updated IndexedFile record for {file_name}")
            return existing
        else:
            # Create new record
            indexed_file = IndexedFile(
                user_email=user_email,
                file_name=file_name,
                file_id=file_id,
                source_type=source_type,
                source_url=source_url,
                file_size=file_size,
                content_type=content_type,
                minio_path=minio_path,
                status=status,
                chunk_count=chunk_count,
                error_message=error_message
            )
            db.add(indexed_file)
            db.commit()
            db.refresh(indexed_file)
            print(f"Created IndexedFile record for {file_name}")
            return indexed_file
    except Exception as e:
        db.rollback()
        print(f"Error creating/updating IndexedFile record: {e}")
        return None


def delete_indexed_file_record(db: Session, user_email: str, file_id: str) -> bool:
    """Delete an IndexedFile record from PostgreSQL."""
    try:
        deleted = db.query(IndexedFile).filter(
            IndexedFile.user_email == user_email,
            IndexedFile.file_id == file_id
        ).delete()
        db.commit()
        return deleted > 0
    except Exception as e:
        db.rollback()
        print(f"Error deleting IndexedFile record: {e}")
        return False


def extract_metadata_with_llm(document_text: str) -> dict:
    """
    Uses a local LLM to extract structured metadata from a document's text.
    Returns empty metadata structure if LLM is unavailable or returns an error.
    This function is designed to fail gracefully - file indexing will continue even without metadata.
    """
    default_metadata = {"Authors": [], "ProjectNames": [], "KeyTopics": []}

    # We use a slice of the text to keep the prompt efficient
    text_slice = document_text[:4000]

    if not text_slice.strip():
        print("--- Skipping metadata extraction: empty document text ---")
        return default_metadata

    # This prompt is engineered to force the LLM to return only JSON
    prompt = f"""
    You are an expert data analyst. Analyze the following document text and extract key metadata entities.
    The possible entities are 'Authors', 'ProjectNames', and 'KeyTopics'.
    Return ONLY a valid JSON object with these keys. The value for each key must be a list of strings.
    If an entity is not found, return an empty list for that key. Do not add any commentary before or after the JSON.

    Example Output:
    {{"Authors": ["John Doe", "Jane Smith"], "ProjectNames": ["Project Phoenix"], "KeyTopics": ["Q3 Budget", "Marketing Strategy"]}}

    Document Text to Analyze:
    ---
    {text_slice}
    ---
    JSON Output:
    """

    try:
        # Call the unified LLM service, specifying we expect a JSON response
        response_str = get_llm_response(prompt, is_json=True)

        # Check if the LLM returned an error string instead of JSON
        if not response_str or response_str.startswith("Error:"):
            print(f"--- LLM returned error, skipping metadata extraction: {response_str[:100] if response_str else 'empty response'} ---")
            return default_metadata

        # Safely parse the JSON string into a Python dictionary
        parsed = json.loads(response_str)

        # Validate the response structure
        if not isinstance(parsed, dict):
            print(f"--- LLM returned non-dict response, using default metadata ---")
            return default_metadata

        # Ensure all expected keys exist with proper types
        result = {
            "Authors": parsed.get("Authors", []) if isinstance(parsed.get("Authors"), list) else [],
            "ProjectNames": parsed.get("ProjectNames", []) if isinstance(parsed.get("ProjectNames"), list) else [],
            "KeyTopics": parsed.get("KeyTopics", []) if isinstance(parsed.get("KeyTopics"), list) else []
        }
        return result

    except json.JSONDecodeError as e:
        print(f"--- LLM metadata extraction failed (JSON parse error): {e} - continuing without metadata ---")
        return default_metadata
    except Exception as e:
        print(f"--- LLM metadata extraction failed: {e} - continuing without metadata ---")
        return default_metadata


def delete_file_from_all_systems(user_email: str, file_name: str, google_file_id: str = None, onedrive_file_id: str = None, parent_email_id: str = None):
    """
    Deletes all traces of a file (Qdrant vectors, MinIO object, database entries) for a specific user.
    Handles new categorized folder structure.
    """
    try:
        print(f"--- Deleting '{file_name}' from all systems for user {user_email} ---")
        print(f"    google_file_id: {google_file_id}, onedrive_file_id: {onedrive_file_id}, parent_email_id: {parent_email_id}")
        
        # 1. Delete from Qdrant
        if google_file_id:
            # If we have a Google file ID, use that for more precise deletion
            user_file_filter = rest.Filter(must=[
                rest.FieldCondition(key="metadata.google_file_id", match=rest.MatchValue(value=google_file_id)),
                rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))
            ])
        elif onedrive_file_id:
            # If we have a OneDrive file ID, use that for more precise deletion
            user_file_filter = rest.Filter(must=[
                rest.FieldCondition(key="metadata.onedrive_file_id", match=rest.MatchValue(value=onedrive_file_id)),
                rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))
            ])
        else:
            # Otherwise use file name
            user_file_filter = rest.Filter(must=[
                rest.FieldCondition(key="metadata.file_name", match=rest.MatchValue(value=file_name)),
                rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))
            ])
        
        for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
            qdrant_client_instance.delete(
                collection_name=coll_name,
                points_selector=rest.FilterSelector(filter=user_file_filter)
            )

        # 2. Delete from MinIO - try multiple possible paths
        # For Google Drive, also check if the file name needs escaping
        file_name_variations = [file_name]
        if '/' in file_name:
            # Try replacing forward slashes with underscores (common escaping)
            file_name_variations.append(file_name.replace('/', '_'))
        if '\\' in file_name:
            # Try replacing backslashes with underscores
            file_name_variations.append(file_name.replace('\\', '_'))
        
        # For Google Drive files, also try with common export extensions
        # Google Docs/Sheets/Slides get exported with extensions
        if google_file_id and not any(file_name.endswith(ext) for ext in ['.pdf', '.docx', '.xlsx', '.pptx', '.txt', '.csv', '.svg', '.ipynb']):
            # File doesn't have an extension, try common Google export formats
            file_name_variations.extend([
                f"{file_name}.docx",  # Google Docs
                f"{file_name}.xlsx",  # Google Sheets  
                f"{file_name}.pptx",  # Google Slides
                f"{file_name}.pdf",   # Could be exported as PDF
                f"{file_name}.txt",   # Plain text export
                f"{file_name}.csv",   # CSV export for sheets
                f"{file_name}.svg",   # Google Drawings
                f"{file_name}.ipynb"  # Google Colab
            ])
        
        print(f"    Trying file name variations: {file_name_variations}")
        
        deleted_from_minio = False
        for fname in file_name_variations:
            possible_paths = [
                get_storage_path(user_email, fname, google_file_id=google_file_id, 
                               onedrive_file_id=onedrive_file_id, parent_email_id=parent_email_id),
                f"{user_email}/{fname}",  # Legacy path for backward compatibility
                f"{user_email}/google_drive/{fname}",
                f"{user_email}/onedrive/{fname}",
                f"{user_email}/gmail/{fname}",
                f"{user_email}/manual_uploads/{fname}"
            ]
            
            for minio_path in possible_paths:
                try:
                    # First check if the object exists
                    minio_client.stat_object("documents", minio_path)
                    # If it exists, delete it
                    minio_client.remove_object("documents", minio_path)
                    print(f"Successfully deleted from MinIO: {minio_path}")
                    deleted_from_minio = True
                    break  # Stop after successful deletion
                except Exception as minio_error:
                    print(f"    Tried path {minio_path}: Not found or error")
                    continue  # Try next path
            
            if deleted_from_minio:
                break
        
        if not deleted_from_minio:
            print(f"Warning: Could not delete {file_name} from MinIO (tried all paths)")
        
        # 3. Delete from database if it's a Google Drive or OneDrive file
        if google_file_id or onedrive_file_id:
            from models import SyncedFile
            db = SessionLocal()
            try:
                file_id = google_file_id if google_file_id else onedrive_file_id
                db.query(SyncedFile).filter(
                    SyncedFile.user_email == user_email,
                    SyncedFile.file_id == file_id
                ).delete(synchronize_session=False)
                db.commit()
                print(f"Deleted from database: file_id={file_id}")
            finally:
                db.close()

    except Exception as e:
        print(f"Error during full deletion of '{file_name}' for user {user_email}: {e}")


def check_for_cancellation(user_email: str, db: SessionLocal) -> bool:
    """Checks the database to see if the user has requested cancellation."""
    user = db.query(User).filter(User.email == user_email).first()
    if user and user.sync_status == 'cancelling':
        print(f"--- Cancellation detected for user {user_email}. Aborting task. ---")
        return True
    return False

def publish_progress(user_email: str, progress: int, message: str, is_done: bool = False, event: str | None = None, task_index: int = None, total_tasks: int = None):
    """
    Publish progress events to Redis for SSE consumption.
    Ensures all values are valid to prevent empty/malformed events.
    """
    channel = f"progress:{user_email}"

    if task_index is not None and total_tasks is not None and total_tasks > 1:
        message = f"[{task_index + 1}/{total_tasks}] {message}"

    # Ensure event is set to 'progress' if not specified (prevents empty event)
    if event is None:
        event = "progress"

    # Ensure progress is always a valid number between 0 and 100
    progress = max(0, min(100, int(progress or 0)))

    # Ensure message is always a string
    message = str(message) if message is not None else "Processing..."

    # Create complete progress data with all required fields
    data = json.dumps({
        "progress": progress,
        "message": message,
        "is_done": bool(is_done),
        "event": event
    })

    try:
        result = sync_redis_client.publish(channel, data)
        print(f"Progress published to {channel}: {message} (listeners: {result})")
    except Exception as e:
        print(f"Error publishing progress: {e}")

def _calculate_weighted_progress(local_progress, start_weight, task_weight, total_weight):
     if total_weight == 0: return 100
     progress_contribution = (local_progress / 100) * task_weight
     overall_percentage = ((start_weight + progress_contribution) / total_weight) * 100
     return int(overall_percentage)

def process_archive(file_path: str, user_email: str):
    with tempfile.TemporaryDirectory() as temp_dir:
        print(f"--- Extracting archive: {os.path.basename(file_path)} to {temp_dir} ---")
        try:
            patoolib.extract_archive(file_path, outdir=temp_dir)
            for root, _, files in os.walk(temp_dir):
                for name in files:
                    extracted_file_path = os.path.join(root, name)
                    ingest_file(extracted_file_path, user_email)
        except patoolib.util.PatoolError as e:
            print(f"!!!!!! ERROR extracting archive {os.path.basename(file_path)}: {e} !!!!!!")


def get_image_embedding(pil_image):
    inputs = get_clip_processor()(images=pil_image, return_tensors="pt")
    with torch.no_grad():
        outputs = get_clip_model().get_image_features(**inputs)
    return outputs[0].numpy().tolist()

def extract_key_frames(video_path, frame_interval=30):
    cap = cv2.VideoCapture(video_path)
    frames = []
    i = 0
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret: break
        if i % frame_interval == 0:
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            frames.append({"frame_number": i, "image": img})
        i += 1
    cap.release()
    return frames

def process_text_based_file(file_path):
    """
    Load and process text-based files. Returns a list of Document objects.
    Includes error handling for corrupt or problematic files.
    """
    file_ext = os.path.splitext(os.path.basename(file_path).lower())[1]

    try:
        if file_ext in PLAIN_TEXT_EXTENSIONS:
            loader = TextLoader(file_path, encoding='utf-8')
        elif file_ext == ".pdf":
            loader = PyPDFLoader(file_path)
        elif file_ext in [".doc", ".docx"]:
            loader = Docx2txtLoader(file_path)
        elif file_ext in [".ppt", ".pptx"]:
            loader = UnstructuredPowerPointLoader(file_path)
        elif file_ext in [".xls", ".xlsx"]:
            loader = UnstructuredExcelLoader(file_path)
        elif file_ext == ".csv":
            loader = CSVLoader(file_path)
        elif file_ext == ".epub":
            loader = UnstructuredEPubLoader(file_path)
        elif file_ext == ".ipynb":
            loader = NotebookLoader(file_path, include_outputs=True, remove_newline=True)
        else:
            loader = UnstructuredFileLoader(file_path)

        return loader.load()

    except Exception as e:
        print(f"!!!!!! Error loading file {file_path}: {e} !!!!!!")
        # Return empty list to allow the ingestion to fail gracefully
        return []

def process_audio(file_path):
    try:
        if not WHISPER_AVAILABLE:
            print(f"Warning: Cannot transcribe audio file {file_path} - Whisper not available")
            return []
        model = whisper.load_model("base")
        result = model.transcribe(file_path, fp16=False)
        text = result.get("text", "").strip()
        return [Document(page_content=text)] if text else []
    except Exception as e:
        print(f"!!!!!! AN ERROR OCCURRED IN process_audio: {e} !!!!!!")
        return []

def store_text_vectors(docs, source_name, source_url, last_modified, user_email: str, google_file_id: str | None = None, extracted_metadata: dict | None = None, parent_email_id: str | None = None, onedrive_file_id: str | None = None):
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    chunked_docs = text_splitter.split_documents(docs)
    if not chunked_docs: return 0
    vectors = get_text_embedder().encode([doc.page_content for doc in chunked_docs]).tolist()
    base_metadata = extracted_metadata or {}
    
    # Generate a unique file_id and determine source_type
    if google_file_id:
        file_id = google_file_id
        source_type = "google_drive"
    elif onedrive_file_id:
        file_id = onedrive_file_id
        source_type = "onedrive"
    elif parent_email_id:
        file_id = hashlib.sha256(f"{user_email}:{source_name}:{parent_email_id}".encode()).hexdigest()[:16]
        source_type = "gmail"
    else:
        # Generate a deterministic file ID for manual uploads
        file_id = hashlib.sha256(f"{user_email}:{source_name}".encode()).hexdigest()[:16]
        source_type = "manual_uploads"
    
    payloads = [{
        "page_content": doc.page_content, 
        # Update the metadata payload creation
        "metadata": {
            "source": source_url, 
            "file_name": source_name,
            "google_file_id": google_file_id,
            "onedrive_file_id": onedrive_file_id,
            "file_id": file_id,  # Always include a file_id
            "source_type": source_type,  # Add source type for categorization
            "user_email": user_email,
            "chunk_id": i, 
            "content_type": "text", 
            "last_modified": last_modified,
            "parent_email_id": parent_email_id,
            **base_metadata  # Unpack the new metadata
        }
    } for i, doc in enumerate(chunked_docs)]
    qdrant_client_instance.upsert(collection_name=TEXT_COLLECTION_NAME, points=rest.Batch(ids=[str(uuid.uuid4()) for _ in payloads], vectors=vectors, payloads=payloads), wait=True)
    print(f"Stored {len(chunked_docs)} text vectors for {source_name} with file_id: {file_id}")
    return len(chunked_docs)

def store_media_vectors(file_path, file_name, source_url, last_modified, user_email: str, google_file_id: str | None = None, parent_email_id: str | None = None, onedrive_file_id: str | None = None):
    file_ext = os.path.splitext(file_name.lower())[1]
    if file_ext in {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".tiff"}:
        pil_image = None
        if file_ext == ".svg":
            try:
                from cairosvg import svg2png
                png_bytes = io.BytesIO()
                svg2png(url=file_path, write_to=png_bytes)
                png_bytes.seek(0)
                pil_image = Image.open(png_bytes).convert("RGB")
            except Exception as e:
                print(f"!!!!!! ERROR converting SVG {file_name}: {e} !!!!!!")
                return
        else:
            try:
                pil_image = Image.open(file_path).convert("RGB")
            except Exception as e:
                print(f"!!!!!! ERROR opening image {file_name}: {e} !!!!!!")
                return
        if pil_image:
            # Generate file_id and determine source_type
            if google_file_id:
                file_id = google_file_id
                source_type = "google_drive"
            elif onedrive_file_id:
                file_id = onedrive_file_id
                source_type = "onedrive"
            elif parent_email_id:
                file_id = hashlib.sha256(f"{user_email}:{file_name}:{parent_email_id}".encode()).hexdigest()[:16]
                source_type = "gmail"
            else:
                file_id = hashlib.sha256(f"{user_email}:{file_name}".encode()).hexdigest()[:16]
                source_type = "manual_uploads"
            
            vector = get_image_embedding(pil_image)
            payload = {"metadata": {
                "source": source_url, 
                "file_name": file_name,
                "google_file_id": google_file_id,
                "onedrive_file_id": onedrive_file_id,
                "file_id": file_id,  # Always include file_id
                "source_type": source_type,  # Add source type
                "user_email": user_email, 
                "content_type": "image", 
                "last_modified": last_modified, 
                "parent_email_id": parent_email_id
            }}
            qdrant_client_instance.upsert(collection_name=MEDIA_COLLECTION_NAME, points=[rest.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, file_name)), vector=vector, payload=payload)], wait=True)
            print(f"Stored image vector for {file_name} with file_id: {file_id}")

    elif file_ext in {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv"}:
        # Generate file_id and determine source_type
        if google_file_id:
            file_id = google_file_id
            source_type = "google_drive"
        elif onedrive_file_id:
            file_id = onedrive_file_id
            source_type = "onedrive"
        elif parent_email_id:
            file_id = hashlib.sha256(f"{user_email}:{file_name}:{parent_email_id}".encode()).hexdigest()[:16]
            source_type = "gmail"
        else:
            file_id = hashlib.sha256(f"{user_email}:{file_name}".encode()).hexdigest()[:16]
            source_type = "manual_uploads"
        
        frames = extract_key_frames(file_path)
        points = []
        for frame_data in frames:
            vector = get_image_embedding(frame_data["image"])
            payload = {"metadata": {
                "source": source_url, 
                "file_name": file_name,
                "google_file_id": google_file_id,
                "onedrive_file_id": onedrive_file_id,
                "file_id": file_id,  # Always include file_id
                "source_type": source_type,  # Add source type
                "user_email": user_email, 
                "content_type": "video", 
                "frame": frame_data["frame_number"], 
                "last_modified": last_modified, 
                "parent_email_id": parent_email_id
            }}
            points.append(rest.PointStruct(id=str(uuid.uuid4()), vector=vector, payload=payload))
        if points:
            qdrant_client_instance.upsert(collection_name=MEDIA_COLLECTION_NAME, points=points, wait=True)
        print(f"Stored {len(frames)} video frame vectors for {file_name} with file_id: {file_id}")

def get_storage_path(user_email: str, file_name: str, source_type: str = None, google_file_id: str = None, parent_email_id: str = None, onedrive_file_id: str = None) -> str:
    """
    Determine the storage path based on the source type.
    Structure: {user_email}/{source_folder}/{file_name}
    """
    # Determine source folder based on parameters
    if google_file_id:
        source_folder = "google_drive"
    elif onedrive_file_id:
        source_folder = "onedrive"
    elif parent_email_id:
        source_folder = "gmail"
    elif source_type:
        source_folder = source_type
    else:
        # Default for manual uploads or URL ingestion
        source_folder = "manual_uploads"
    
    return f"{user_email}/{source_folder}/{file_name}"

def ingest_file(file_path: str, user_email: str, google_file_id: str | None = None, parent_email_id: str | None = None,
                file_name: str = None, start_weight: int = 0, task_weight: int = 100, total_weight: int = 100, task_index: int = 0, total_tasks: int = 1, onedrive_file_id: str = None, source_url_param: str = None):
    db = SessionLocal()
    chunk_count = 0  # Track number of chunks created
    try:
        if not file_name:
            file_name = os.path.basename(file_path)

        # Generate a unique file_id for tracking
        if google_file_id:
            file_id = google_file_id
            source_type = 'google_drive'
        elif onedrive_file_id:
            file_id = onedrive_file_id
            source_type = 'onedrive'
        elif parent_email_id:
            file_id = hashlib.sha256(f"{user_email}:{parent_email_id}:{file_name}".encode()).hexdigest()[:16]
            source_type = 'email'
        else:
            # Manual upload or URL - generate a unique ID
            file_id = hashlib.sha256(f"{user_email}:{file_name}:{os.path.getmtime(file_path) if os.path.exists(file_path) else ''}".encode()).hexdigest()[:16]
            source_type = 'url' if source_url_param else 'manual_upload'

        if check_for_cancellation(user_email, db):
            # Clean up on cancellation
            delete_file_from_all_systems(user_email, file_name, google_file_id)
            # Delete temp file if it exists
            if os.path.exists(file_path) and "temp_files" in file_path:
                try:
                    os.remove(file_path)
                except:
                    pass
            return

        print(f"--- Starting ingestion for: {file_name} by user: {user_email} (file_id: {file_id}) ---")
        is_manual_upload = not google_file_id and not onedrive_file_id and not parent_email_id
        is_batch_mode = total_weight > task_weight

        if is_manual_upload and not file_name.startswith('downloaded_file'):
            publish_progress(user_email, 25, f"Processing: {file_name}", is_done=False)

        file_ext = os.path.splitext(file_name.lower())[1]
        
        if file_ext in ARCHIVE_EXTENSIONS:
            process_archive(file_path, user_email)
            return

        # Use new categorized storage path
        minio_object_name = get_storage_path(user_email, file_name, 
                                            google_file_id=google_file_id, 
                                            parent_email_id=parent_email_id,
                                            onedrive_file_id=onedrive_file_id)
        bucket_name = "documents"
        minio_client.fput_object(bucket_name, minio_object_name, file_path)
        source_url = f"http://{settings.minio_endpoint}/{bucket_name}/{minio_object_name}"
        last_modified = os.path.getmtime(file_path)
        
        if check_for_cancellation(user_email, db):
            delete_file_from_all_systems(user_email, file_name, google_file_id)
            if os.path.exists(file_path) and "temp_files" in file_path:
                try:
                    os.remove(file_path)
                except:
                    pass
            return

        for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
            qdrant_client_instance.delete(
                collection_name=coll_name,
                points_selector=rest.FilterSelector(filter=rest.Filter(must=[
                    rest.FieldCondition(key="metadata.file_name", match=rest.MatchValue(value=file_name)),
                    rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))
                ]))
            )
        # Report progress for this file if using progress tracker
        if google_file_id and task_weight:
            from progress_tracker import progress_tracker
            result = progress_tracker.update_task_progress(
                user_email, task_weight, file_name, is_complete=False, progress_percent=60
            )
            if result:
                publish_progress(user_email, result['progress'], f"Analyzing: {file_name}", is_done=False)
        elif is_batch_mode:
            publish_progress(user_email, _calculate_weighted_progress(40, start_weight, task_weight, total_weight), f"Processing: {file_name}")
        if file_ext in {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".tiff"}:
            if check_for_cancellation(user_email, db):
                delete_file_from_all_systems(user_email, file_name)
                return
            store_media_vectors(file_path, file_name, source_url, last_modified, user_email, google_file_id=google_file_id, parent_email_id=parent_email_id, onedrive_file_id=onedrive_file_id)
            # Report 90% progress for images
            if google_file_id and task_weight:
                result = progress_tracker.update_task_progress(
                    user_email, task_weight, file_name, is_complete=False, progress_percent=90
                )
                if result:
                    publish_progress(user_email, result['progress'], f"Finalizing image: {file_name}", is_done=False)
            elif is_batch_mode:
                publish_progress(user_email, _calculate_weighted_progress(90, start_weight, task_weight, total_weight), f"Analyzing image: {file_name}")
        elif file_ext in {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv"}:
            if check_for_cancellation(user_email, db):
                delete_file_from_all_systems(user_email, file_name)
                return
            if is_batch_mode:
                publish_progress(user_email, _calculate_weighted_progress(50, start_weight, task_weight, total_weight), f"Analyzing video frames: {file_name}")
            store_media_vectors(file_path, file_name, source_url, last_modified, user_email, google_file_id=google_file_id, parent_email_id=parent_email_id, onedrive_file_id=onedrive_file_id)
            if is_batch_mode:
                publish_progress(user_email, _calculate_weighted_progress(65, start_weight, task_weight, total_weight), f"Transcribing audio from: {file_name}")
            documents = process_audio(file_path)
            if documents:
                full_transcript = " ".join([doc.page_content for doc in documents])
                print(f"--- Extracting metadata from video transcript: {file_name} ---")
                extracted_metadata = extract_metadata_with_llm(full_transcript)
                if is_batch_mode:
                    publish_progress(user_email, _calculate_weighted_progress(85, start_weight, task_weight, total_weight), f"Saving transcript: {file_name}")
                stored_chunks = store_text_vectors(documents, file_name, source_url, last_modified, user_email, google_file_id=google_file_id, extracted_metadata=extracted_metadata, onedrive_file_id=onedrive_file_id)
                if stored_chunks:
                    chunk_count = stored_chunks
        elif file_ext in {".mp3", ".wav", ".m4a"}:
            if check_for_cancellation(user_email, db):
                delete_file_from_all_systems(user_email, file_name)
                return
            if is_batch_mode:
                publish_progress(user_email, _calculate_weighted_progress(50, start_weight, task_weight, total_weight), f"Transcribing audio: {file_name}")
            documents = process_audio(file_path)
            if documents:
                full_transcript = " ".join([doc.page_content for doc in documents])
                print(f"--- Extracting metadata from audio transcript: {file_name} ---")
                extracted_metadata = extract_metadata_with_llm(full_transcript)
                if is_batch_mode:
                    publish_progress(user_email, _calculate_weighted_progress(85, start_weight, task_weight, total_weight), f"Saving transcript: {file_name}")
                stored_chunks = store_text_vectors(documents, file_name, source_url, last_modified, user_email, google_file_id=google_file_id, extracted_metadata=extracted_metadata, onedrive_file_id=onedrive_file_id)
                if stored_chunks:
                    chunk_count = stored_chunks
        elif file_ext in PLAIN_TEXT_EXTENSIONS or file_ext in DOCUMENT_EXTENSIONS:
            if check_for_cancellation(user_email, db):
                delete_file_from_all_systems(user_email, file_name)
                return
            documents = process_text_based_file(file_path)
            if is_batch_mode:
                publish_progress(user_email, _calculate_weighted_progress(50, start_weight, task_weight, total_weight), f"Extracted text from {file_name}")
            if not documents:
                print(f"--- File is empty or unreadable, aborting ingestion: {file_name} ---")
                # Clean up the empty file from Minio storage
                # Determine correct storage path for empty file cleanup
                minio_object_name = get_storage_path(
                    user_email, file_name, 
                    google_file_id=google_file_id,
                    onedrive_file_id=onedrive_file_id,
                    parent_email_id=parent_email_id
                )
                minio_client.remove_object("documents", minio_object_name)
                
                final_progress = 100 if not is_batch_mode else _calculate_weighted_progress(100, start_weight, task_weight, total_weight)
                publish_progress(user_email, final_progress, f"Error: '{file_name}' is empty or unreadable.", is_done=True, event="refresh_ui")
                
                # Exit the function early and close the database session
                db.close()
                return 
            # --- ADD THIS NEW LOGIC BLOCK ---
            # 1. Combine the text for metadata extraction.
            full_text = " ".join([doc.page_content for doc in documents])
            if is_batch_mode:
                publish_progress(user_email, _calculate_weighted_progress(65, start_weight, task_weight, total_weight), "Analyzing content with AI...")
            if check_for_cancellation(user_email, db):
                delete_file_from_all_systems(user_email, file_name)
                return
            print(f"--- Extracting metadata from {file_name} with local LLM... ---")
            extracted_metadata = extract_metadata_with_llm(full_text)
            if documents:
                if is_batch_mode:
                    publish_progress(user_email, _calculate_weighted_progress(85, start_weight, task_weight, total_weight), f"Saving insights for {file_name}")
                stored_chunks = store_text_vectors(documents, file_name, source_url, last_modified, user_email, google_file_id=google_file_id, extracted_metadata=extracted_metadata, parent_email_id=parent_email_id, onedrive_file_id=onedrive_file_id)
                if stored_chunks:
                    chunk_count = stored_chunks
                # Send completion for batch mode text files
                if is_batch_mode:
                    final_progress = _calculate_weighted_progress(100, start_weight, task_weight, total_weight)
                    # Update progress tracker for proper completion
                    if progress_tracker:
                        result = progress_tracker.update_task_progress(user_email, task_weight, file_name, is_complete=True, progress_percent=100)
                        if result and result.get('is_complete'):
                            publish_progress(user_email, 100, "All files processed successfully!", is_done=True, event="refresh_ui")
                        else:
                            publish_progress(user_email, final_progress, f"Completed: {file_name}", is_done=False)
        else:
            print(f"--- WARNING: Unsupported file type, skipping: {file_ext} ---")

        # Create/update IndexedFile record in PostgreSQL for successful ingestion
        if is_manual_upload or source_url_param:
            file_size = os.path.getsize(file_path) if os.path.exists(file_path) else None
            minio_path = get_storage_path(user_email, file_name, google_file_id=google_file_id,
                                         onedrive_file_id=onedrive_file_id, parent_email_id=parent_email_id)
            create_or_update_indexed_file(
                db=db,
                user_email=user_email,
                file_name=file_name,
                file_id=file_id,
                source_type=source_type,
                source_url=source_url_param,
                file_size=file_size,
                content_type=file_ext.lstrip('.') if file_ext else None,
                minio_path=minio_path,
                status='indexed',
                chunk_count=chunk_count
            )

        if is_manual_upload:
            publish_progress(user_email, 100, f"'{file_name}' is ready.", is_done=True, event="refresh_ui")

    except Exception as e:
        print(f"!!!!!! A CRITICAL ERROR occurred in ingest_file for {file_path}: {e} !!!!!!")
        # Record the failure in the database
        if 'file_id' in locals() and 'source_type' in locals():
            create_or_update_indexed_file(
                db=db,
                user_email=user_email,
                file_name=file_name if 'file_name' in locals() else os.path.basename(file_path),
                file_id=file_id,
                source_type=source_type,
                status='failed',
                error_message=str(e)
            )
        if 'is_manual_upload' in locals() and is_manual_upload:
            publish_progress(user_email, 100, f"Failed to process '{file_name}'.", is_done=True, event="refresh_ui")
    finally:
        db.close()

def ingest_url(url: str, user_email: str):
    try:
        publish_progress(user_email, 10, f"Downloading from URL...", is_done=False)
        headers = {'User-Agent': 'Mozilla/5.0'}
        with requests.get(url, headers=headers, allow_redirects=True, timeout=30, stream=True) as response:
            response.raise_for_status()
            content_type = response.headers.get('Content-Type', '')
            with tempfile.TemporaryDirectory() as temp_dir:
                parsed_url = urlparse(url)
                original_filename = os.path.basename(unquote(parsed_url.path))
                if 'text/html' in content_type:
                    original_filename = re.sub(r'[\W_]+', '_', parsed_url.netloc + parsed_url.path) + ".txt"
                elif 'application/pdf' in content_type and not original_filename.lower().endswith('.pdf'):
                    original_filename += ".pdf"
                if not original_filename or original_filename == ".pdf":
                    original_filename = "downloaded_file.pdf" if 'application/pdf' in content_type else "scraped_page.txt"
                temp_file_path = os.path.join(temp_dir, original_filename)
                with open(temp_file_path, 'wb') as f:
                    if 'text/html' in content_type:
                        full_response = requests.get(url, headers=headers, timeout=30)
                        soup = BeautifulSoup(full_response.content, 'html.parser')
                        text_content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
                        f.write(text_content.encode('utf-8'))
                    else:
                        for chunk in response.iter_content(chunk_size=8192):
                            f.write(chunk)
                publish_progress(user_email, 50, f"Processing downloaded file...", is_done=False, event="refresh_ui")
                ingest_file(temp_file_path, user_email, source_url_param=url)
                publish_progress(user_email, 100, "URL content processed successfully.", is_done=True, event="refresh_ui")
    except requests.RequestException as e:
        print(f"Could not process URL {url}: {e}")
        publish_progress(user_email, 100, f"Failed to download from URL.", is_done=True, event="refresh_ui")


def ingest_email(user_email: str, message_id: str):
    """
    Fetches an email from Gmail, ingests its body, and processes its attachments.
    """
    try:
        publish_progress(user_email, 10, f"Fetching email...", is_done=False)
        email_data = get_email_content(user_email, message_id)

        if not email_data or email_data.get("error"):
            raise Exception(f"Failed to retrieve email content: {email_data.get('error')}")

        metadata = email_data.get("metadata", {})
        body = email_data.get("body", "")
        attachments = email_data.get("attachments", [])
        
        # 1. Ingest the email body
        if body:
            publish_progress(user_email, 30, f"Processing email body...", is_done=False)
            vector = get_text_embedder().encode(body).tolist()
            
            # Use the Gmail message ID as a unique ID for the email body's vector
            point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, message_id))

            # Generate file_id for email
            email_file_name = metadata.get("subject", "Untitled Email")
            file_id = hashlib.sha256(f"{user_email}:email:{message_id}".encode()).hexdigest()[:16]
            
            qdrant_client_instance.upsert(
                collection_name=TEXT_COLLECTION_NAME,
                points=[rest.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload={
                        "page_content": body,
                        "metadata": {
                            "source": f"https://mail.google.com/mail/u/0/#inbox/{metadata.get('threadId')}",
                            "source_type": "email",
                            "file_name": email_file_name,
                            "file_id": file_id,  # Always include file_id
                            "user_email": user_email,
                            "email_id": message_id,
                            "thread_id": metadata.get("threadId"),
                            "sender": metadata.get("from"),
                            "date": metadata.get("date"),
                        }
                    }
                )],
                wait=True
            )
            print(f"Stored text vector for email ID {message_id}")

        # 2. Ingest attachments
        total_attachments = len(attachments)
        for i, attachment in enumerate(attachments):
            filename = attachment.get("filename")
            data = attachment.get("data")
            
            if not filename or not data:
                continue

            publish_progress(user_email, 50 + int((i/total_attachments) * 50), f"Processing attachment: {filename}", is_done=False)
            
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_file_path = os.path.join(temp_dir, filename)
                with open(temp_file_path, "wb") as f:
                    f.write(data)
                
                # Call existing ingest_file function, passing the parent email ID for linking
                ingest_file(temp_file_path, user_email, parent_email_id=message_id)

        publish_progress(user_email, 100, f"Email '{metadata.get('subject', '')}' processed.", is_done=True, event="refresh_ui")

    except Exception as e:
        print(f"!!!!!! A CRITICAL ERROR occurred in ingest_email for message {message_id}: {e} !!!!!!")
        publish_progress(user_email, 100, f"Failed to process email.", is_done=True, event="refresh_ui")


def bulk_ingest_emails(user_email: str, category: str):
    """
    Orchestrates the bulk ingestion of all emails in a category by dispatching Celery tasks.
    """
    from celery_worker import ingest_email_task
    publish_progress(user_email, 0, f"Starting bulk sync for '{category}'...", is_done=False)
    
    all_ids = get_all_message_ids(user_email, category)
    if not all_ids:
        publish_progress(user_email, 100, "No emails found to sync.", is_done=True, event="refresh_ui")
        return

    # Check which emails are already synced
    qdrant_client_instance = qdrant_client.QdrantClient(url=settings.qdrant_url)
    points, _ = qdrant_client_instance.scroll(
        collection_name=TEXT_COLLECTION_NAME,
        scroll_filter=rest.Filter(must=[
            rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
            rest.FieldCondition(key="metadata.email_id", match=rest.MatchAny(any=all_ids))
        ]),
        limit=len(all_ids), with_payload=["metadata.email_id"]
    )
    synced_ids = {p.payload["metadata"]["email_id"] for p in points}
    
    ids_to_ingest = [email_id for email_id in all_ids if email_id not in synced_ids]
    
    if not ids_to_ingest:
        publish_progress(user_email, 100, "All emails are already up to date.", is_done=True, event="refresh_ui")
        return

    # Dispatch individual ingestion tasks
    publish_progress(user_email, 5, f"Found {len(ids_to_ingest)} new emails. Queueing for ingestion...", is_done=False)
    for i, email_id in enumerate(ids_to_ingest):
        ingest_email_task.delay(user_email, email_id)
    
    # The final 'done' message will be sent by the last completing task, 
    # but we can send a "Queueing complete" message.
    publish_progress(user_email, 100, f"All {len(ids_to_ingest)} new emails have been queued.", is_done=False)