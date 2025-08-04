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
# THE FIX IS HERE: We only need to import one task
from celery_worker import ingest_file_task, ingest_url_task

load_dotenv()

# --- Define Constants and Models ---
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"
text_embedder_model = SentenceTransformer('all-MiniLM-L6-v2')
clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
qdrant_client_instance = qdrant_client.QdrantClient(url="http://localhost:6333")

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

# --- API Endpoints ---
@app.get("/sources")
def get_sources():
    try:
        # Scroll through all points in both collections to get their payloads
        text_points, _ = qdrant_client_instance.scroll(
            collection_name=TEXT_COLLECTION_NAME, 
            limit=10000, 
            with_payload=True, 
            with_vectors=False
        )
        media_points, _ = qdrant_client_instance.scroll(
            collection_name=MEDIA_COLLECTION_NAME, 
            limit=10000, 
            with_payload=True, 
            with_vectors=False
        )

        # Use a set comprehension to efficiently find all unique filenames from text sources
        text_files = { 
            p.payload['metadata']['file_name'] 
            for p in text_points 
            if p.payload and p.payload.get('metadata') and p.payload['metadata'].get('file_name')
        }
        
        # Do the same for media sources
        media_files = { 
            p.payload['metadata']['file_name'] 
            for p in media_points 
            if p.payload and p.payload.get('metadata') and p.payload['metadata'].get('file_name')
        }
        
        # Combine the sets and return a sorted list
        unique_filenames = text_files.union(media_files)
        return {"sources": sorted(list(unique_filenames))}
        
    except Exception as e:
        print(f"ERROR in /sources endpoint: {e}")
        return {"sources": []}

@app.post("/ingest_url", summary="Ingest content from a URL")
def ingest_from_url(request: UrlRequest):
    """Accepts a URL and hands it off to a background worker."""
    ingest_url_task.delay(request.url)
    return {"status": "success", "url": request.url, "message": "URL accepted for background processing."}

@app.post("/upload")
def upload_document(file: UploadFile = File(...)):
    # This single endpoint handles all file and URL ingestions now
    temp_dir = "temp_files"
    os.makedirs(temp_dir, exist_ok=True)
    temp_file_path = os.path.join(temp_dir, file.filename)
    with open(temp_file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    ingest_file_task.delay(temp_file_path)
    return {"status": "success", "filename": file.filename, "message": "File accepted for background processing."}

@app.post("/delete")
def delete_document(request: FilenameRequest):
    filename_to_delete = request.filename
    try:
        for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
            qdrant_client_instance.delete(
                collection_name=coll_name,
                points_selector=rest.FilterSelector(filter=rest.Filter(must=[rest.FieldCondition(key="metadata.file_name",match=rest.MatchValue(value=filename_to_delete))]))
            )
        minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
        minio_client.remove_object("documents", filename_to_delete)
    except Exception as e:
        print(f"Error during delete: {e}")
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